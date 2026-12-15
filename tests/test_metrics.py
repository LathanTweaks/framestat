from __future__ import annotations

import pytest

from framestat.metrics import compute, percentile, stutter_flags
from framestat.parsers import Capture


def cap(values: list[float]) -> Capture:
    return Capture(source="x", label="x", frame_times_ms=tuple(values), fmt="plain")


def test_percentile_matches_numpy_linear() -> None:
    data = [1.0, 2.0, 3.0, 4.0]
    assert percentile(data, 0) == 1.0
    assert percentile(data, 100) == 4.0
    assert percentile(data, 50) == pytest.approx(2.5)
    assert percentile(data, 99) == pytest.approx(3.97)


def test_percentile_validation() -> None:
    with pytest.raises(ValueError):
        percentile([], 50)
    with pytest.raises(ValueError):
        percentile([1.0], 101)


def test_constant_60fps() -> None:
    m = compute(cap([1000 / 60] * 600))
    assert m.avg_fps == pytest.approx(60.0)
    assert m.low1_fps == pytest.approx(60.0)
    assert m.duration_s == pytest.approx(10.0)
    assert m.stutter_frames == 0


def test_average_fps_is_time_weighted() -> None:
    # One 100 ms frame and nine 10 ms frames: 10 frames in 190 ms.
    m = compute(cap([100.0] + [10.0] * 9))
    assert m.avg_fps == pytest.approx(10 * 1000 / 190)


def test_one_percent_low_uses_slowest_frames() -> None:
    values = [10.0] * 990 + [50.0] * 10
    m = compute(cap(values))
    assert m.low1_fps == pytest.approx(20.0)
    assert m.low01_fps == pytest.approx(20.0)
    assert m.max_ms == 50.0


def test_stutter_detects_spikes_not_slow_scenes() -> None:
    values = [10.0] * 100 + [40.0] + [10.0] * 100 + [30.0] * 100
    flags = stutter_flags(values)
    assert sum(flags) == 1
    assert flags[100]


def test_stutter_validation() -> None:
    with pytest.raises(ValueError):
        stutter_flags([1.0, 2.0], factor=1.0)
    with pytest.raises(ValueError):
        stutter_flags([1.0, 2.0], window=4)


def test_needs_two_frames() -> None:
    with pytest.raises(ValueError, match="at least 2 frames"):
        compute(cap([16.0]))
