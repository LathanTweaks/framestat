from __future__ import annotations

import json
from pathlib import Path

import pytest

from framestat.desktop import AnalysisRequest, analyze

from .conftest import write_plain


def test_desktop_summary_and_exports(tmp_path: Path) -> None:
    file = write_plain(tmp_path / "capture.csv", [10.0, 10.0, 10.0])
    result = analyze(AnalysisRequest((file,)))
    assert "Avg FPS" in result.text
    assert result.headers[2] == "Avg FPS"
    assert result.rows[0][2] == "100.0"
    assert json.loads(result.json)["runs"][0]["avg_fps"] == 100.0
    assert "Content-Security-Policy" in result.html


def test_desktop_compare(tmp_path: Path) -> None:
    baseline = write_plain(tmp_path / "before.csv", [10.0, 10.0, 10.0])
    candidate = write_plain(tmp_path / "after.csv", [12.0, 12.0, 12.0])
    result = analyze(AnalysisRequest((baseline,), (candidate,), True))
    assert "Baseline: 1 run(s)" in result.text
    assert result.headers[-1] == "Verdict"
    assert result.rows[0][-1] == "not enough runs"
    assert json.loads(result.json)["comparisons"][0]["verdict"] == "not enough runs"


def test_desktop_rejects_same_recording_twice(tmp_path: Path) -> None:
    file = write_plain(tmp_path / "capture.csv", [10.0, 10.0])
    with pytest.raises(ValueError, match="already supplied"):
        analyze(AnalysisRequest((file,), (file,), True))


def test_desktop_validates_inputs() -> None:
    with pytest.raises(ValueError, match="at least one recording"):
        analyze(AnalysisRequest(()))
    with pytest.raises(ValueError, match="candidate recording"):
        analyze(AnalysisRequest((Path("input.csv"),), (), True))
    with pytest.raises(ValueError, match="finite"):
        analyze(AnalysisRequest((Path("input.csv"),), trim_start=float("nan")))
