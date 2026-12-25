"""Text, JSON and self-contained HTML output."""

from __future__ import annotations

import html
import json
import math
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .compare import IMPROVED, NO_CHANGE, NOT_ENOUGH, REGRESSED, MetricComparison
from .metrics import RunMetrics
from .parsers import Capture


def _fmt(value: float | None, digits: int = 1) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    return f"{value:.{digits}f}"


def _signed(value: float | None, digits: int = 1) -> str:
    if value is None or not math.isfinite(value):
        return "n/a"
    return f"{value:+.{digits}f}"


def _signed_pct(value: float | None) -> str:
    return f"{_signed(value)}%" if value is not None and math.isfinite(value) else "n/a"


def protect_inputs(output: Path, inputs: Sequence[Path]) -> None:
    """Never replace a capture directly, through a symlink, or through a hardlink."""
    for source in inputs:
        if output.resolve() == source.resolve() or (
            output.exists() and source.exists() and output.samefile(source)
        ):
            raise ValueError(f"Report output cannot replace a capture: {source}")


def _finite_or_none(value: float | None) -> float | None:
    return value if value is not None and math.isfinite(value) else None


# ---------------------------------------------------------------- text


def summary_table(runs: Sequence[RunMetrics]) -> str:
    headers = ["Run", "Frames", "Secs", "Avg FPS", "1% low", "0.1% low", "P99 ms", "Stutter %"]
    rows = [
        [
            r.label,
            str(r.frames),
            _fmt(r.duration_s),
            _fmt(r.avg_fps),
            _fmt(r.low1_fps),
            _fmt(r.low01_fps),
            _fmt(r.p99_ms, 2),
            _fmt(r.stutter_pct, 2),
        ]
        for r in runs
    ]
    widths = [max(len(h), *(len(row[i]) for row in rows)) for i, h in enumerate(headers)]
    lines = [
        "  ".join(
            h.ljust(w) if i == 0 else h.rjust(w) for i, (h, w) in enumerate(zip(headers, widths, strict=True))
        )
    ]
    lines.append("  ".join("-" * w for w in widths))
    for row in rows:
        lines.append(
            "  ".join(
                c.ljust(w) if i == 0 else c.rjust(w) for i, (c, w) in enumerate(zip(row, widths, strict=True))
            )
        )
    return "\n".join(lines)


_SYMBOL = {IMPROVED: "better", REGRESSED: "WORSE", NO_CHANGE: "same", NOT_ENOUGH: "?"}


def comparison_text(results: Sequence[MetricComparison], n_base: int, n_cand: int) -> str:
    lines = [f"Baseline: {n_base} run(s)   Candidate: {n_cand} run(s)", ""]
    for r in results:
        ci = (
            f"95% CI {_signed_pct(r.ci_low_pct)} to {_signed_pct(r.ci_high_pct)}"
            if r.ci_low_pct is not None
            else "no CI"
        )
        p = f"p={r.p_value:.3f}" if r.p_value is not None else "p=n/a"
        lines.append(
            f"{r.label}: {_fmt(r.baseline_mean, 2)} -> {_fmt(r.candidate_mean, 2)} {r.unit} "
            f"({_signed_pct(r.change_pct)}, {ci}, {p})  [{_SYMBOL[r.verdict]}: {r.verdict}]"
        )
        noisy = [
            name
            for name, cv in (("baseline", r.baseline_cv_pct), ("candidate", r.candidate_cv_pct))
            if cv is not None and cv > 5
        ]
        if noisy:
            lines.append(
                f"  note: {' and '.join(noisy)} runs vary by more than 5% from each other; results are noisy"
            )
        if r.note:
            lines.append(f"  note: {r.note}")
    return "\n".join(lines)


# ---------------------------------------------------------------- json


def to_json(
    runs: Sequence[RunMetrics] | None = None,
    comparisons: Sequence[MetricComparison] | None = None,
    captures: Sequence[Capture] | None = None,
) -> str:
    payload: dict[str, object] = {"framestat_version": __version__}
    if captures is not None:
        payload["inputs"] = [
            {
                "label": c.label,
                "source": c.source,
                "format": c.fmt,
                "application": c.application,
                "frames": c.frames,
                "skipped_rows": c.skipped_rows,
                "notes": list(c.notes),
            }
            for c in captures
        ]
    if runs is not None:
        payload["runs"] = [r.to_dict() for r in runs]
    if comparisons is not None:
        payload["comparisons"] = [
            {
                "metric": c.metric,
                "label": c.label,
                "unit": c.unit,
                "higher_is_better": c.higher_is_better,
                "baseline": list(c.baseline),
                "candidate": list(c.candidate),
                "baseline_mean": c.baseline_mean,
                "candidate_mean": c.candidate_mean,
                "change_pct": _finite_or_none(c.change_pct),
                "ci95_pct": [_finite_or_none(c.ci_low_pct), _finite_or_none(c.ci_high_pct)],
                "p_value": c.p_value,
                "verdict": c.verdict,
                "note": c.note,
            }
            for c in comparisons
        ]
    return json.dumps(payload, indent=2, allow_nan=False, default=lambda o: None)


# ---------------------------------------------------------------- html

_CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#1b1f24;--muted:#5b6470;--line:#d8dde3;
--a:#2563eb;--b:#d97706;--good:#15803d;--bad:#b91c1c;--card:#f6f8fa}
@media (prefers-color-scheme:dark){:root{--bg:#0d1117;--fg:#e6edf3;--muted:#9aa4af;
--line:#30363d;--a:#60a5fa;--b:#fbbf24;--good:#4ade80;--bad:#f87171;--card:#161b22}}
body{font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);
color:var(--fg);margin:0 auto;max-width:1000px;padding:24px}
h1{font-size:1.5rem;margin:0 0 4px}h2{font-size:1.15rem;margin:28px 0 8px}
.muted{color:var(--muted)}table{border-collapse:collapse;width:100%;margin:8px 0}
th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right}
th:first-child,td:first-child{text-align:left}th{font-weight:600}
.verdict{font-weight:600}.improved{color:var(--good)}.regressed{color:var(--bad)}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px 16px}
svg{width:100%;height:auto;display:block}.legend span{margin-right:16px}
.swatch{display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:4px;vertical-align:-1px}
footer{margin-top:32px;font-size:.85rem;color:var(--muted)}
"""


def _downsample(values: Sequence[float], buckets: int = 600) -> list[tuple[float, float]]:
    """Keep the min and max of each bucket so spikes stay visible."""
    n = len(values)
    if n <= buckets * 2:
        return [(float(i), v) for i, v in enumerate(values)]
    points: list[tuple[float, float]] = []
    size = n / buckets
    for b in range(buckets):
        lo = int(b * size)
        hi = max(lo + 1, int((b + 1) * size))
        chunk = values[lo:hi]
        i_min = lo + min(range(len(chunk)), key=chunk.__getitem__)
        i_max = lo + max(range(len(chunk)), key=chunk.__getitem__)
        for i in sorted({i_min, i_max}):
            points.append((float(i), values[i]))
    return points


def _frametime_svg(series: Sequence[tuple[str, Sequence[float], str]]) -> str:
    width, height, pad = 960, 260, 36
    longest = max(len(s[1]) for s in series)
    all_values = sorted(v for s in series for v in s[1])
    from .metrics import percentile

    top = max(1.0, percentile(all_values, 99.9) * 1.15)
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Frame time over the run">',
    ]
    for frac in (0, 0.25, 0.5, 0.75, 1):
        y = height - pad - frac * (height - 2 * pad)
        parts.append(
            f'<line x1="{pad}" x2="{width - 8}" y1="{y:.1f}" y2="{y:.1f}" stroke="var(--line)"/>'
            f'<text x="4" y="{y + 4:.1f}" font-size="11" fill="var(--muted)">{top * frac:.0f}</text>'
        )
    for _label, values, color in series:
        pts = _downsample(values)
        coords = " ".join(
            f"{pad + (x / max(1, longest - 1)) * (width - pad - 8):.1f},"
            f"{height - pad - min(v, top) / top * (height - 2 * pad):.1f}"
            for x, v in pts
        )
        parts.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="1" opacity="0.8" points="{coords}"/>'
        )
    parts.append(
        f'<text x="{pad}" y="{height - 8}" font-size="11" fill="var(--muted)">'
        "frame number → (ms on the vertical axis)</text></svg>"
    )
    return "".join(parts)


def _runs_table(runs: Sequence[RunMetrics]) -> str:
    head = (
        "<tr><th>Run</th><th>Frames</th><th>Seconds</th><th>Avg FPS</th><th>1% low</th>"
        "<th>0.1% low</th><th>P99 ms</th><th>Stutter %</th></tr>"
    )
    rows = "".join(
        f"<tr><td>{html.escape(r.label)}</td><td>{r.frames}</td><td>{_fmt(r.duration_s)}</td>"
        f"<td>{_fmt(r.avg_fps)}</td><td>{_fmt(r.low1_fps)}</td><td>{_fmt(r.low01_fps)}</td>"
        f"<td>{_fmt(r.p99_ms, 2)}</td><td>{_fmt(r.stutter_pct, 2)}</td></tr>"
        for r in runs
    )
    return f"<table>{head}{rows}</table>"


def _comparison_table(results: Sequence[MetricComparison]) -> str:
    head = (
        "<tr><th>Metric</th><th>Baseline</th><th>Candidate</th><th>Change</th>"
        "<th>95% CI</th><th>p</th><th>Verdict</th></tr>"
    )
    rows = []
    for r in results:
        ci = (
            f"{_signed_pct(r.ci_low_pct)} to {_signed_pct(r.ci_high_pct)}"
            if r.ci_low_pct is not None
            else "n/a"
        )
        p = f"{r.p_value:.3f}" if r.p_value is not None else "n/a"
        css = r.verdict if r.verdict in (IMPROVED, REGRESSED) else ""
        rows.append(
            f"<tr><td>{html.escape(r.label)}</td><td>{_fmt(r.baseline_mean, 2)} {html.escape(r.unit)}</td>"
            f"<td>{_fmt(r.candidate_mean, 2)} {html.escape(r.unit)}</td><td>{_signed_pct(r.change_pct)}</td>"
            f"<td>{ci}</td><td>{p}</td>"
            f'<td class="verdict {css}">{html.escape(r.verdict)}</td></tr>'
        )
    notes = "".join(f"<li>{html.escape(r.label)}: {html.escape(r.note)}</li>" for r in results if r.note)
    note_html = f'<ul class="muted">{notes}</ul>' if notes else ""
    return f"<table>{head}{''.join(rows)}</table>{note_html}"


def to_html(
    *,
    title: str,
    baseline: Sequence[tuple[Capture, RunMetrics]],
    candidate: Sequence[tuple[Capture, RunMetrics]] | None = None,
    comparisons: Sequence[MetricComparison] | None = None,
    stutter_factor: float = 2.0,
) -> str:
    """Build a single-file HTML report with no external resources."""
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    body: list[str] = [
        f"<h1>{html.escape(title)}</h1>",
        f'<p class="muted">Generated by FrameStat {html.escape(__version__)} on {generated}</p>',
    ]
    if comparisons is not None and candidate is not None:
        body.append("<h2>Did it change?</h2>")
        body.append(
            '<p class="muted">Each run counts as one sample. A verdict needs a permutation-test '
            "p-value at or below alpha and a nonzero change at least as large as the minimum effect.</p>"
        )
        body.append(f'<div class="card">{_comparison_table(comparisons)}</div>')
        series = [(c.label, c.frame_times_ms, "var(--a)") for c, _ in baseline]
        series += [(c.label, c.frame_times_ms, "var(--b)") for c, _ in candidate]
        body.append("<h2>Frame times</h2>")
        body.append(
            '<p class="legend"><span><i class="swatch" style="background:var(--a)"></i>Baseline</span>'
            '<span><i class="swatch" style="background:var(--b)"></i>Candidate</span></p>'
        )
        body.append(_frametime_svg(series))
        body.append("<h2>Baseline runs</h2>" + _runs_table([m for _, m in baseline]))
        body.append("<h2>Candidate runs</h2>" + _runs_table([m for _, m in candidate]))
    else:
        series = [(c.label, c.frame_times_ms, "var(--a)") for c, _ in baseline]
        body.append("<h2>Frame times</h2>")
        body.append(_frametime_svg(series))
        body.append("<h2>Runs</h2>" + _runs_table([m for _, m in baseline]))
    notes = [f"{c.label}: {n}" for c, _ in list(baseline) + list(candidate or []) for n in c.notes]
    if notes:
        body.append(
            "<h2>Input notes</h2><ul>" + "".join(f"<li>{html.escape(n)}</li>" for n in notes) + "</ul>"
        )
    body.append(
        "<footer>1% low = average FPS of the slowest 1% of frames. P99 = 99th percentile frame time. "
        f"Stutter = a frame over {stutter_factor:g} times the median of its 21 neighbours.</footer>"
    )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" '
        "content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        f"<title>{html.escape(title)}</title><style>{_CSS}</style></head><body>"
        + "".join(body)
        + "</body></html>"
    )
