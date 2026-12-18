from __future__ import annotations

import pytest

from framestat.parsers import Capture, CaptureError
from framestat.window import trim_capture


def test_discards_partial_frames_without_rescaling() -> None:
    capture = Capture("example", "example", (100.0, 200.0, 300.0, 400.0), "plain")
    kept = trim_capture(capture, 0.05, 0.1)
    assert kept.frame_times_ms == (200.0, 300.0)
    assert "kept 2 of 4" in kept.notes[-1]


def test_respects_decimal_boundary_roundoff() -> None:
    capture = Capture("example", "example", (0.1,) * 10, "plain")
    assert len(trim_capture(capture, 0.0002, 0.0003).frame_times_ms) == 5
    assert trim_capture(capture, 0, 0) is capture


def test_rejects_window_that_is_too_short() -> None:
    capture = Capture("example", "example", (100.0,) * 3, "plain")
    with pytest.raises(CaptureError, match="leaves 1 complete frame"):
        trim_capture(capture, 0.1, 0.1)
