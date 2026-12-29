"""Command-line interface."""

from __future__ import annotations

import argparse
import glob
import math
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .compare import REGRESSED, compare
from .metrics import DEFAULT_COMPARE_METRICS, METRICS, RunMetrics, compute
from .parsers import DEFAULT_MAX_BYTES, Capture, CaptureError, load_many
from .report import comparison_text, protect_inputs, summary_table, to_html, to_json
from .window import trim_capture

EXIT_OK = 0
EXIT_REGRESSION = 1
EXIT_USAGE = 2


def _positive_float(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be finite and greater than 0")
    return value


def _nonnegative_float(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError("must be finite and nonnegative")
    return value


def _alpha(text: str) -> float:
    value = _positive_float(text)
    if value >= 1:
        raise argparse.ArgumentTypeError("must be between 0 and 1")
    return value


def _metric_list(text: str) -> list[str]:
    names = [n.strip() for n in text.split(",") if n.strip()]
    unknown = [n for n in names if n not in METRICS]
    if unknown or not names:
        raise argparse.ArgumentTypeError(
            f"unknown metric(s) {', '.join(unknown) or '(none)'}; choose from {', '.join(METRICS)}"
        )
    return names


def _add_input_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--app", help="only use frames from this application (e.g. game.exe)")
    p.add_argument("--column", help="name of the frame-time column, if FrameStat cannot find it")
    p.add_argument(
        "--stutter-factor",
        type=_positive_float,
        default=2.0,
        help="a frame counts as stutter above this multiple of the local median (default 2.0)",
    )
    p.add_argument(
        "--trim-start",
        metavar="SECONDS",
        type=_nonnegative_float,
        default=0.0,
        help="discard the first SECONDS of every run (e.g. warm-up)",
    )
    p.add_argument(
        "--trim-end",
        metavar="SECONDS",
        type=_nonnegative_float,
        default=0.0,
        help="discard the last SECONDS of every run (e.g. stopping the capture)",
    )
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")
    p.add_argument("--html", type=Path, metavar="FILE", help="also write a self-contained HTML report")
    p.add_argument(
        "--max-bytes",
        type=int,
        default=DEFAULT_MAX_BYTES,
        help=argparse.SUPPRESS,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="framestat",
        description="Measure frame-time captures and find out whether a change really helped.",
    )
    parser.add_argument("--version", action="version", version=f"framestat {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    s = sub.add_parser("summary", help="show metrics for one or more captures")
    s.add_argument("files", nargs="+", type=Path, help="capture files (CSV or CapFrameX JSON)")
    _add_input_options(s)

    c = sub.add_parser("compare", help="compare baseline runs with candidate runs")
    c.add_argument("-b", "--baseline", nargs="+", type=Path, required=True, help="runs before the change")
    c.add_argument("-c", "--candidate", nargs="+", type=Path, required=True, help="runs after the change")
    c.add_argument(
        "--metrics",
        type=_metric_list,
        default=list(DEFAULT_COMPARE_METRICS),
        help=f"comma-separated metrics (default {','.join(DEFAULT_COMPARE_METRICS)})",
    )
    c.add_argument("--alpha", type=_alpha, default=0.05, help="significance level (default 0.05)")
    c.add_argument(
        "--min-effect",
        type=float,
        default=1.0,
        help="ignore changes smaller than this many percent (default 1.0)",
    )
    c.add_argument("--seed", type=int, default=0, help="random seed for resampling (default 0)")
    c.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="exit with status 1 if any metric regressed (for CI)",
    )
    _add_input_options(c)

    sub.add_parser("metrics", help="list available metrics")
    return parser


def _expand_paths(paths: Sequence[Path]) -> list[Path]:
    """Accept wildcards even when the shell does not expand them."""
    expanded: list[Path] = []
    for path in paths:
        pattern = str(path)
        if not glob.has_magic(pattern) or path.exists():
            expanded.append(path)
            continue
        matches = sorted(glob.glob(pattern))
        if not matches:
            raise CaptureError(f"{pattern}: no files match this pattern")
        expanded.extend(Path(match) for match in matches)
    return expanded


def _load(paths: Sequence[Path], args: argparse.Namespace) -> list[tuple[Capture, RunMetrics]]:
    captures = load_many(paths, app=args.app, column=args.column, max_bytes=args.max_bytes)
    trimmed = [trim_capture(c, args.trim_start, args.trim_end) for c in captures]
    return [(c, compute(c, stutter_factor=args.stutter_factor)) for c in trimmed]


def _require_distinct_files(baseline: Sequence[Path], candidate: Sequence[Path]) -> None:
    """Each input recording may contribute to only one side, once."""
    seen: dict[tuple[int, int] | Path, Path] = {}
    for path in (*baseline, *candidate):
        try:
            stat = path.stat()
            identity: tuple[int, int] | Path = (stat.st_dev, stat.st_ino) if stat.st_ino else path.resolve()
        except OSError as exc:
            raise CaptureError(f"{path}: cannot read file ({exc.strerror or exc})") from exc
        if identity in seen:
            raise CaptureError(
                f"{path}: capture file was already supplied as {seen[identity]}; record each run separately"
            )
        seen[identity] = path


def _print_notes(pairs: Sequence[tuple[Capture, RunMetrics]]) -> None:
    for capture, _ in pairs:
        for note in capture.notes:
            print(f"note: {capture.label}: {note}", file=sys.stderr)
        if capture.skipped_rows:
            print(
                f"note: {capture.label}: skipped {capture.skipped_rows} row(s) without a valid frame time",
                file=sys.stderr,
            )


def _write_html(path: Path, content: str, inputs: Sequence[Path]) -> None:
    try:
        protect_inputs(path, inputs)
        path.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise CaptureError(f"{path}: cannot write report ({exc.strerror or exc})") from exc
    print(f"wrote {path}", file=sys.stderr)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "metrics":
            for name, (label, unit, higher) in METRICS.items():
                print(f"{name:12} {label} [{unit}, {'higher' if higher else 'lower'} is better]")
            return EXIT_OK

        if args.command == "summary":
            pairs = _load(_expand_paths(args.files), args)
            _print_notes(pairs)
            runs = [m for _, m in pairs]
            if args.json:
                print(to_json(runs=runs, captures=[c for c, _ in pairs]))
            else:
                print(summary_table(runs))
            if args.html:
                _write_html(
                    args.html,
                    to_html(title="FrameStat summary", baseline=pairs, stutter_factor=args.stutter_factor),
                    [Path(c.source) for c, _ in pairs],
                )
            return EXIT_OK

        baseline = _expand_paths(args.baseline)
        candidate = _expand_paths(args.candidate)
        _require_distinct_files(baseline, candidate)
        base = _load(baseline, args)
        cand = _load(candidate, args)
        _print_notes(base + cand)
        results = compare(
            [m for _, m in base],
            [m for _, m in cand],
            args.metrics,
            alpha=args.alpha,
            min_effect_pct=args.min_effect,
            seed=args.seed,
        )
        if args.json:
            print(
                to_json(
                    runs=[m for _, m in base + cand],
                    comparisons=results,
                    captures=[c for c, _ in base + cand],
                )
            )
        else:
            print(comparison_text(results, len(base), len(cand)))
        if args.html:
            _write_html(
                args.html,
                to_html(
                    title="FrameStat comparison",
                    baseline=base,
                    candidate=cand,
                    comparisons=results,
                    stutter_factor=args.stutter_factor,
                ),
                [Path(c.source) for c, _ in base + cand],
            )
        if args.fail_on_regression and any(r.verdict == REGRESSED for r in results):
            return EXIT_REGRESSION
        return EXIT_OK
    except (CaptureError, ValueError, KeyError) as exc:
        message = exc.args[0] if isinstance(exc, KeyError) and exc.args else exc
        print(f"framestat: error: {message}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
