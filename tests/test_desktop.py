from __future__ import annotations

import json
from pathlib import Path

import pytest

from framestat.desktop import AnalysisRequest, analyze, save_report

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


def test_export_never_overwrites_captures_or_existing_files(tmp_path: Path) -> None:
    capture = write_plain(tmp_path / "input.csv", [10.0, 10.0])
    original = capture.read_bytes()
    result = analyze(AnalysisRequest((capture,)))
    for kind in ("html", "json"):
        with pytest.raises(ValueError, match="cannot replace"):
            save_report(capture, result, kind, (capture,))
        assert capture.read_bytes() == original
    destination = tmp_path / "existing.html"
    destination.write_text("previous report")
    with pytest.raises(FileExistsError):
        save_report(destination, result, "html", (capture,))
    assert destination.read_text() == "previous report"
    new = tmp_path / "new.html"
    save_report(new, result, "html", (capture,))
    assert new.read_text().startswith("<!DOCTYPE html>")


@pytest.mark.parametrize("link_kind", ["hardlink", "symlink"])
def test_export_rejects_link_to_capture(tmp_path: Path, link_kind: str) -> None:
    import os

    capture = write_plain(tmp_path / "input.csv", [10.0, 10.0])
    alias = tmp_path / "alias.html"
    try:
        if link_kind == "hardlink":
            os.link(capture, alias)
        else:
            alias.symlink_to(capture)
    except OSError:
        pytest.skip("filesystem does not support requested link type")
    original = capture.read_bytes()
    with pytest.raises(ValueError, match="cannot replace"):
        save_report(alias, analyze(AnalysisRequest((capture,))), "html", (capture,))
    assert capture.read_bytes() == original
