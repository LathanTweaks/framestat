"""Select the steady-state portion of a frame-time capture."""

from __future__ import annotations

import math
from dataclasses import replace

from .parsers import Capture, CaptureError


def trim_capture(capture: Capture, start_s: float, end_s: float) -> Capture:
    """Keep only whole frame intervals inside the requested elapsed-time window."""
    if any(not math.isfinite(seconds) or seconds < 0 for seconds in (start_s, end_s)):
        raise ValueError("trim times must be finite and nonnegative")
    if start_s == end_s == 0:
        return capture

    frames = capture.frame_times_ms
    total = math.fsum(frames)
    start_ms = start_s * 1000
    end_ms = total - end_s * 1000
    first, stop = len(frames), 0
    # Tolerate floating-point round-off at boundaries, not partial frames.
    tolerance = math.ulp(total) * 4
    elapsed = correction = 0.0
    if end_ms > start_ms:
        for index, frame in enumerate(frames):
            adjusted = frame - correction
            next_elapsed = elapsed + adjusted
            correction = (next_elapsed - elapsed) - adjusted
            if next_elapsed > end_ms + tolerance:
                break
            if elapsed >= start_ms - tolerance:
                first = min(first, index)
                stop = index + 1
            elapsed = next_elapsed
    kept = frames[first:stop]
    if len(kept) < 2:
        raise CaptureError(
            f"{capture.label}: trimming {start_s:g} s from the start and {end_s:g} s from the end "
            f"leaves {len(kept)} complete frame(s); at least 2 are needed"
        )
    note = (
        f"Trim window: {start_s:g} s from start, {end_s:g} s from end; "
        f"kept {len(kept)} of {len(frames)} valid frames."
    )
    return replace(capture, frame_times_ms=kept, notes=(*capture.notes, note))
