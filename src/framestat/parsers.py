"""Readers for frame-time capture files.

Every reader returns one or more :class:`Capture` objects. A capture holds the
frame times (in milliseconds) of one run of one application.

Supported inputs:

* PresentMon CSV, both the 1.x column names and the 2.x column names
  (``MsBetweenPresents`` / ``msBetweenPresents`` / ``FrameTime``).
  Tools that write PresentMon-style CSV (for example CapFrameX CSV exports)
  are read the same way.
* CapFrameX session JSON (``Runs[].CaptureData.MsBetweenPresents``); each run
  in the file becomes its own capture.
* MangoHud CSV logs (``frametime`` column after the system-info header).
* Plain text or single-column CSV with one frame time in ms per line.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import math
import zlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

#: Frame times above this (ms) are treated as invalid rows. One minute per
#: frame is far beyond any real stall and usually means a corrupt row.
MAX_FRAME_TIME_MS = 60_000.0

#: Refuse to read inputs larger than this many bytes (after decompression).
DEFAULT_MAX_BYTES = 512 * 1024 * 1024

# Column names that hold the time between frames, in priority order.
_FRAME_TIME_COLUMNS = (
    "MsBetweenPresents",
    "msBetweenPresents",
    "FrameTime",
    "frametime",
    "FrameTimeMs",
    "frame_time_ms",
)
_APP_COLUMNS = ("Application", "application", "ProcessName")
_PID_COLUMNS = ("ProcessID", "ProcessId", "pid")
_SWAPCHAIN_COLUMNS = ("SwapChainAddress",)
_COMPOSITORS = {"dwm.exe"}


class CaptureError(ValueError):
    """Raised when an input file cannot be read as a frame-time capture."""


@dataclass(frozen=True)
class Capture:
    """Frame times of one run."""

    source: str
    label: str
    frame_times_ms: tuple[float, ...]
    fmt: str
    application: str | None = None
    skipped_rows: int = 0
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def frames(self) -> int:
        return len(self.frame_times_ms)


def _read_text(path: Path, max_bytes: int) -> str:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise CaptureError(f"{path}: cannot read file ({exc.strerror or exc})") from exc
    if size > max_bytes:
        raise CaptureError(
            f"{path}: file is {size} bytes, larger than the {max_bytes}-byte limit "
            "(raise it with --max-bytes)"
        )
    raw = path.read_bytes()
    if raw[:2] == b"\x1f\x8b":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:
                raw = gz.read(max_bytes + 1)
        except (OSError, EOFError, zlib.error) as exc:
            raise CaptureError(f"{path}: not a valid gzip file ({exc})") from exc
        if len(raw) > max_bytes:
            raise CaptureError(f"{path}: decompressed data exceeds {max_bytes} bytes")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise CaptureError(f"{path}: file is not UTF-8 or UTF-16 text") from exc


def _parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    value = value.strip()
    if not value or value.upper() == "NA":
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    if not math.isfinite(number) or number <= 0 or number > MAX_FRAME_TIME_MS:
        return None
    return number


def _first(names: Iterable[str], header: Sequence[str]) -> str | None:
    present = set(header)
    for name in names:
        if name in present:
            return name
    return None


def _clean(values: Iterable[object]) -> tuple[list[float], int]:
    frames: list[float] = []
    skipped = 0
    for value in values:
        number = _parse_float(str(value)) if value is not None else None
        if number is None:
            skipped += 1
        else:
            frames.append(number)
    return frames, skipped


def _read_json(path: Path, text: str) -> list[Capture]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CaptureError(f"{path}: invalid JSON ({exc.msg} at line {exc.lineno})") from exc
    if not isinstance(data, dict) or not isinstance(data.get("Runs"), list):
        raise CaptureError(f"{path}: JSON is not a CapFrameX session (no 'Runs' list)")
    info = data.get("Info") if isinstance(data.get("Info"), dict) else {}
    app = info.get("ProcessName") or info.get("GameName") if isinstance(info, dict) else None
    captures: list[Capture] = []
    for index, run in enumerate(data["Runs"], start=1):
        capture_data = run.get("CaptureData") if isinstance(run, dict) else None
        values = capture_data.get("MsBetweenPresents") if isinstance(capture_data, dict) else None
        if not isinstance(values, list):
            raise CaptureError(f"{path}: run {index} has no CaptureData.MsBetweenPresents list")
        frames, skipped = _clean(values)
        if not frames:
            raise CaptureError(f"{path}: run {index} contains no valid frame times")
        label = f"{path.name}#run{index}" if len(data["Runs"]) > 1 else path.name
        captures.append(
            Capture(
                source=str(path),
                label=label,
                frame_times_ms=tuple(frames),
                fmt="capframex-json",
                application=str(app) if app else None,
                skipped_rows=skipped,
            )
        )
    if not captures:
        raise CaptureError(f"{path}: CapFrameX session has no runs")
    return captures


def _find_header(lines: list[str]) -> int:
    """Return the index of the line that holds the frame-time column header."""
    for index, line in enumerate(lines[:64]):
        cells = [c.strip() for c in next(csv.reader([line]), [])]
        if _first(_FRAME_TIME_COLUMNS, cells):
            return index
    return -1


def _read_csv(path: Path, text: str, app: str | None, column: str | None) -> list[Capture]:
    lines = text.splitlines()
    if column:
        header_index = next(
            (
                i
                for i, line in enumerate(lines[:64])
                if column in [c.strip() for c in next(csv.reader([line]), [])]
            ),
            -1,
        )
        if header_index < 0:
            raise CaptureError(f"{path}: no column named {column!r} in the first 64 lines")
    else:
        header_index = _find_header(lines)
    if header_index < 0:
        return _read_plain(path, lines)

    reader = csv.DictReader(io.StringIO("\n".join(lines[header_index:])))
    header = [h.strip() for h in (reader.fieldnames or [])]
    reader.fieldnames = header
    ft_column = column or _first(_FRAME_TIME_COLUMNS, header)
    assert ft_column is not None
    app_column = _first(_APP_COLUMNS, header)
    pid_column = _first(_PID_COLUMNS, header)
    sc_column = _first(_SWAPCHAIN_COLUMNS, header)
    is_mangohud = ft_column == "frametime" and "fps" in header
    fmt = "mangohud-csv" if is_mangohud else "presentmon-csv"

    groups: dict[tuple[str, str, str], list[float]] = {}
    skipped: dict[tuple[str, str, str], int] = {}
    for row in reader:
        key = (
            (row.get(app_column) or "").strip() if app_column else "",
            (row.get(pid_column) or "").strip() if pid_column else "",
            (row.get(sc_column) or "").strip() if sc_column else "",
        )
        if app and key[0].lower() != app.lower():
            continue
        number = _parse_float(row.get(ft_column))
        if number is None:
            skipped[key] = skipped.get(key, 0) + 1
        else:
            groups.setdefault(key, []).append(number)

    if not groups:
        if app:
            raise CaptureError(f"{path}: no valid frames for application {app!r}")
        raise CaptureError(f"{path}: column {ft_column!r} contains no valid frame times")

    # The desktop compositor presents at the monitor's refresh rate and often has
    # more frames than the game itself, so it is only chosen when nothing else is.
    candidates = [k for k in groups if k[0].lower() not in _COMPOSITORS] or list(groups)
    best_key = max(candidates, key=lambda k: len(groups[k]))
    notes: list[str] = []
    others = sorted(((k, len(v)) for k, v in groups.items() if k != best_key), key=lambda kv: -kv[1])
    if others:
        shown = ", ".join(f"{k[0] or '?'} (pid {k[1] or '?'}, {n} frames)" for k, n in others[:3])
        more = f" and {len(others) - 3} more" if len(others) > 3 else ""
        notes.append(
            f"file has {len(groups)} swap chains; using {best_key[0] or 'unnamed'} "
            f"(pid {best_key[1] or '?'}), the busiest one that is not the desktop compositor. "
            f"Ignored: {shown}{more}. Use --app to choose."
        )
    if is_mangohud:
        notes.append(
            "MangoHud logs one row per frame only when log_interval=0; "
            "with a larger interval the frame times are samples."
        )
    return [
        Capture(
            source=str(path),
            label=path.name,
            frame_times_ms=tuple(groups[best_key]),
            fmt=fmt,
            application=best_key[0] or None,
            skipped_rows=skipped.get(best_key, 0),
            notes=tuple(notes),
        )
    ]


def _read_plain(path: Path, lines: list[str]) -> list[Capture]:
    frames: list[float] = []
    skipped = 0
    for line in lines:
        cell = line.split(",")[0].strip()
        if not cell or cell.startswith("#"):
            continue
        number = _parse_float(cell)
        if number is None:
            skipped += 1
        else:
            frames.append(number)
    if not frames:
        raise CaptureError(
            f"{path}: no frame-time column found (expected one of "
            f"{', '.join(_FRAME_TIME_COLUMNS)}) and no numbers per line"
        )
    if skipped > len(frames):
        raise CaptureError(f"{path}: most lines are not numbers; this does not look like a frame-time file")
    return [
        Capture(
            source=str(path),
            label=path.name,
            frame_times_ms=tuple(frames),
            fmt="plain",
            skipped_rows=skipped,
        )
    ]


def load(
    path: str | Path,
    *,
    app: str | None = None,
    column: str | None = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> list[Capture]:
    """Read a capture file and return its runs.

    ``app`` keeps only rows whose application name matches (case-insensitive).
    ``column`` forces the frame-time column name for CSV input.
    """
    p = Path(path)
    if not p.is_file():
        raise CaptureError(f"{p}: file not found")
    text = _read_text(p, max_bytes)
    if text.lstrip().startswith(("{", "[")):
        return _read_json(p, text)
    return _read_csv(p, text, app, column)


def load_many(
    paths: Iterable[str | Path],
    *,
    app: str | None = None,
    column: str | None = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> list[Capture]:
    captures: list[Capture] = []
    for path in paths:
        captures.extend(load(path, app=app, column=column, max_bytes=max_bytes))
    return captures
