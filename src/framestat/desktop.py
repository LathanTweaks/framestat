"""Desktop-friendly analysis and export workflow, separate from Tk widgets."""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

from .cli import _require_distinct_files
from .compare import compare
from .metrics import DEFAULT_COMPARE_METRICS, RunMetrics, compute
from .parsers import Capture, load_many
from .report import comparison_text, protect_inputs, summary_table, to_html, to_json
from .window import trim_capture


@dataclass(frozen=True)
class AnalysisRequest:
    baseline: tuple[Path, ...]
    candidate: tuple[Path, ...] = ()
    compare_mode: bool = False
    app: str = ""
    trim_start: float = 0.0
    trim_end: float = 0.0


@dataclass(frozen=True)
class AnalysisResult:
    text: str
    html: str
    json: str
    headers: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


def analyze(request: AnalysisRequest) -> AnalysisResult:
    """Run the same parser, metrics, comparison, and reports as the CLI."""
    if not request.baseline:
        raise ValueError("Add at least one recording.")
    if request.compare_mode and not request.candidate:
        raise ValueError("Add at least one candidate recording.")
    if not all(math.isfinite(v) and v >= 0 for v in (request.trim_start, request.trim_end)):
        raise ValueError("Trim times must be finite and nonnegative.")

    def load(paths: tuple[Path, ...]) -> list[tuple[Capture, RunMetrics]]:
        captures = load_many(paths, app=request.app.strip() or None)
        trimmed = [trim_capture(c, request.trim_start, request.trim_end) for c in captures]
        return [(c, compute(c)) for c in trimmed]

    if request.compare_mode:
        _require_distinct_files(request.baseline, request.candidate)
    baseline = load(request.baseline)
    candidate = load(request.candidate) if request.compare_mode else []
    pairs = baseline + candidate
    results = (
        compare(
            [m for _, m in baseline],
            [m for _, m in candidate],
            DEFAULT_COMPARE_METRICS,
        )
        if request.compare_mode
        else None
    )
    title = "FrameStat comparison" if request.compare_mode else "FrameStat summary"
    report = (
        comparison_text(results, len(baseline), len(candidate))
        if results is not None
        else summary_table([m for _, m in baseline])
    )
    notes: list[str] = []
    for cap, _ in pairs:
        notes.extend(f"{cap.label}: {note}" for note in cap.notes)
        if cap.skipped_rows:
            notes.append(f"{cap.label}: skipped {cap.skipped_rows} invalid frame-time rows")
    if notes:
        report += "\n\nInput notes\n" + "\n".join(notes)
    if results is not None:
        headers = ("Metric", "Baseline", "Candidate", "Change", "p-value", "Verdict")
        rows = tuple(
            (
                result.label,
                f"{result.baseline_mean:.2f} {result.unit}",
                f"{result.candidate_mean:.2f} {result.unit}",
                f"{result.change_pct:+.1f}%" if math.isfinite(result.change_pct) else "n/a",
                f"{result.p_value:.3f}" if result.p_value is not None else "n/a",
                result.verdict,
            )
            for result in results
        )
    else:
        headers = ("Recording", "Frames", "Avg FPS", "1% low", "P99 ms", "Stutter")
        rows = tuple(
            (
                metrics.label,
                str(metrics.frames),
                f"{metrics.avg_fps:.1f}",
                f"{metrics.low1_fps:.1f}",
                f"{metrics.p99_ms:.2f}",
                f"{metrics.stutter_pct:.2f}%",
            )
            for _, metrics in baseline
        )
    return AnalysisResult(
        headers=headers,
        rows=rows,
        text=report,
        html=to_html(
            title=title,
            baseline=baseline,
            candidate=candidate if request.compare_mode else None,
            comparisons=results,
        ),
        json=to_json(
            runs=[m for _, m in pairs],
            comparisons=results,
            captures=[c for c, _ in pairs],
        ),
    )


def save_report(path: Path, result: AnalysisResult, kind: str, inputs: tuple[Path, ...]) -> None:
    """Create a fresh local report; do not replace captures or existing files."""
    protect_inputs(path, inputs)
    if kind == "html":
        content = result.html
    elif kind == "json":
        content = result.json
    else:
        raise ValueError("Unknown report format")
    # Exclusive creation closes the check/write race and refuses even dangling links.
    with path.open("x", encoding="utf-8") as stream:
        stream.write(content)


def main() -> int:
    """Launch the optional graphical interface with a useful missing-Tk error."""
    try:
        from tkinter import TclError

        from .gui import run
    except ImportError:
        print("FrameStat desktop requires Tkinter (included with most Python installers).", file=sys.stderr)
        print("The framestat command-line tool is still available.", file=sys.stderr)
        return 2
    try:
        run()
    except TclError as exc:
        print(f"FrameStat desktop could not open a window: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
