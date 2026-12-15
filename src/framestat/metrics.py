"""Per-run performance metrics computed from frame times."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from .parsers import Capture

#: Metric name -> (label, unit, higher_is_better)
METRICS: dict[str, tuple[str, str, bool]] = {
    "avg_fps": ("Average FPS", "fps", True),
    "low1_fps": ("1% low FPS (average of slowest 1%)", "fps", True),
    "low01_fps": ("0.1% low FPS (average of slowest 0.1%)", "fps", True),
    "p1_fps": ("P1 FPS (99th percentile frame time)", "fps", True),
    "median_ms": ("Median frame time", "ms", False),
    "p99_ms": ("99th percentile frame time", "ms", False),
    "stutter_pct": ("Stutter frames", "%", False),
}

DEFAULT_COMPARE_METRICS = ("avg_fps", "low1_fps", "p99_ms", "stutter_pct")


def percentile(sorted_values: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile (same method as NumPy's default).

    ``sorted_values`` must already be sorted ascending; ``q`` is 0-100.
    """
    if not sorted_values:
        raise ValueError("percentile of empty data")
    if not 0 <= q <= 100:
        raise ValueError("q must be between 0 and 100")
    position = (len(sorted_values) - 1) * q / 100
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(sorted_values[lower])
    weight = position - lower
    return float(sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight)


def _slowest_average_fps(sorted_values: Sequence[float], fraction: float) -> float:
    count = max(1, math.ceil(len(sorted_values) * fraction))
    slowest = sorted_values[-count:]
    return 1000.0 / (sum(slowest) / len(slowest))


def stutter_flags(frame_times: Sequence[float], factor: float = 2.0, window: int = 21) -> list[bool]:
    """Mark frames that take more than ``factor`` times the local median.

    The local median is taken over a centred window of ``window`` frames, so a
    scene that is slow everywhere is not counted as stutter; only sudden
    spikes are.
    """
    if factor <= 1:
        raise ValueError("stutter factor must be greater than 1")
    if window < 3 or window % 2 == 0:
        raise ValueError("stutter window must be an odd number of at least 3")
    n = len(frame_times)
    half = window // 2
    flags: list[bool] = []
    for i, value in enumerate(frame_times):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        local = sorted(frame_times[lo:hi])
        median = (
            local[len(local) // 2]
            if len(local) % 2
            else ((local[len(local) // 2 - 1] + local[len(local) // 2]) / 2)
        )
        flags.append(value > factor * median)
    return flags


@dataclass(frozen=True)
class RunMetrics:
    label: str
    frames: int
    duration_s: float
    avg_fps: float
    low1_fps: float
    low01_fps: float
    p1_fps: float
    median_ms: float
    p99_ms: float
    max_ms: float
    stutter_frames: int
    stutter_pct: float

    def get(self, name: str) -> float:
        if name not in METRICS:
            raise KeyError(f"unknown metric {name!r}; choose from {', '.join(METRICS)}")
        return float(getattr(self, name))

    def to_dict(self) -> dict[str, float | int | str]:
        return asdict(self)


def compute(capture: Capture, *, stutter_factor: float = 2.0) -> RunMetrics:
    """Compute metrics for one capture."""
    frames = capture.frame_times_ms
    if len(frames) < 2:
        raise ValueError(f"{capture.label}: need at least 2 frames, got {len(frames)}")
    ordered = sorted(frames)
    total_ms = sum(frames)
    flags = stutter_flags(frames, stutter_factor)
    stutters = sum(flags)
    p99 = percentile(ordered, 99)
    return RunMetrics(
        label=capture.label,
        frames=len(frames),
        duration_s=total_ms / 1000.0,
        avg_fps=len(frames) * 1000.0 / total_ms,
        low1_fps=_slowest_average_fps(ordered, 0.01),
        low01_fps=_slowest_average_fps(ordered, 0.001),
        p1_fps=1000.0 / p99,
        median_ms=percentile(ordered, 50),
        p99_ms=p99,
        max_ms=ordered[-1],
        stutter_frames=stutters,
        stutter_pct=100.0 * stutters / len(frames),
    )
