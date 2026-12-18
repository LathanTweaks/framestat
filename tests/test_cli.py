from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from framestat.cli import EXIT_OK, EXIT_REGRESSION, EXIT_USAGE, main

from .conftest import synthetic_run, write_plain


def make_runs(tmp_path: Path, prefix: str, mean: float, count: int = 5) -> list[str]:
    return [
        str(
            write_plain(
                tmp_path / f"{prefix}{i}.txt", synthetic_run(mean, seed=sum(map(ord, prefix)) * 100 + i)
            )
        )
        for i in range(count)
    ]


def test_summary_text(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["summary", str(fixtures / "presentmon_test_case_0_v1.csv")]) == EXIT_OK
    out = capsys.readouterr()
    assert "Avg FPS" in out.out
    assert "dwm.exe" in out.err


def test_summary_json(fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["summary", "--json", "--app", "dwm.exe", str(fixtures / "presentmon_test_case_0.csv")]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["runs"][0]["frames"] == 197
    assert data["inputs"][0]["application"] == "dwm.exe"


def test_compare_detects_improvement_and_writes_html(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = make_runs(tmp_path, "base", 10.0)
    cand = make_runs(tmp_path, "cand", 8.0)
    report = tmp_path / "report.html"
    code = main(["compare", "-b", *base, "-c", *cand, "--html", str(report)])
    assert code == EXIT_OK
    out = capsys.readouterr().out
    assert "Average FPS" in out and "improved" in out
    page = report.read_text(encoding="utf-8")
    assert page.startswith("<!DOCTYPE html>")
    assert "Content-Security-Policy" in page
    assert "<script" not in page and "http://" not in page and "https://" not in page


def test_fail_on_regression_exit_code(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base = make_runs(tmp_path, "base", 8.0)
    cand = make_runs(tmp_path, "cand", 10.0)
    assert main(["compare", "-b", *base, "-c", *cand]) == EXIT_OK
    assert main(["compare", "-b", *base, "-c", *cand, "--fail-on-regression"]) == EXIT_REGRESSION
    assert "regressed" in capsys.readouterr().out


def test_compare_json_is_strict_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base = make_runs(tmp_path, "b", 10.0, count=2)
    cand = make_runs(tmp_path, "c", 9.0, count=2)
    assert main(["compare", "--json", "-b", *base, "-c", *cand]) == EXIT_OK
    data = json.loads(capsys.readouterr().out)
    assert data["comparisons"][0]["verdict"] == "not enough runs"
    assert data["comparisons"][0]["p_value"] is None


# Windows does not allow < or > in file names, so it gets a name with & and ' instead.
EVIL_NAME, ESCAPED = (
    ("R&D 'test'", "R&amp;D &#x27;test&#x27;")
    if sys.platform == "win32"
    else ("<img src=x onerror=alert(1)>", "&lt;img src=x onerror=alert(1)&gt;")
)


def test_html_escapes_file_names(tmp_path: Path) -> None:
    evil = write_plain(tmp_path / f"{EVIL_NAME}.txt", [16.0, 17.0, 16.5])
    out = tmp_path / "r.html"
    assert main(["summary", str(evil), "--html", str(out)]) == EXIT_OK
    page = out.read_text(encoding="utf-8")
    assert EVIL_NAME not in page
    assert ESCAPED in page


@pytest.mark.parametrize(
    "argv",
    [
        ["summary", "does-not-exist.csv"],
        ["compare", "-b", "nope.csv", "-c", "nope2.csv"],
    ],
)
def test_errors_are_reported_cleanly(argv: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    assert main(argv) == EXIT_USAGE
    assert "framestat: error:" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["compare", "-b", "a", "-c", "b", "--alpha", "2"],
        ["compare", "-b", "a", "-c", "b", "--metrics", "bogus"],
        ["summary", "x", "--stutter-factor", "-1"],
        ["summary", "x", "--stutter-factor", "nan"],
        ["compare", "-b", "a", "-c", "b", "--alpha", "nan"],
    ],
)
def test_bad_arguments_exit_2(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2


def test_metrics_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["metrics"]) == EXIT_OK
    assert "low1_fps" in capsys.readouterr().out


def test_unwritable_html_path(tmp_path: Path, fixtures: Path, capsys: pytest.CaptureFixture[str]) -> None:
    target = tmp_path / "missing-dir" / "r.html"
    assert (
        main(["summary", str(fixtures / "presentmon_test_case_0.csv"), "--html", str(target)]) == EXIT_USAGE
    )
    assert "cannot write report" in capsys.readouterr().err


@pytest.mark.parametrize("same_side", [True, False])
def test_compare_rejects_repeated_recording(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], same_side: bool
) -> None:
    first = write_plain(tmp_path / "first.txt", [16.0, 17.0, 16.5])
    second = write_plain(tmp_path / "second.txt", [14.0, 15.0, 15.5])
    argv = ["compare", "-b", str(first)]
    if same_side:
        argv.append(str(first))
    argv.extend(["-c", str(second if same_side else first)])
    assert main(argv) == EXIT_USAGE
    assert "capture file was already supplied" in capsys.readouterr().err


def test_compare_rejects_hardlinked_recording(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    first = write_plain(tmp_path / "first.txt", [16.0, 17.0, 16.5])
    alias = tmp_path / "alias.txt"
    try:
        os.link(first, alias)
    except OSError:
        pytest.skip("filesystem does not support hard links")
    assert main(["compare", "-b", str(first), "-c", str(alias)]) == EXIT_USAGE
    assert "capture file was already supplied" in capsys.readouterr().err


def test_compare_accepts_literal_glob_arguments(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    make_runs(tmp_path, "base", 10.0, count=1)
    make_runs(tmp_path, "cand", 8.0, count=1)
    assert main(["compare", "-b", str(tmp_path / "base*.txt"), "-c", str(tmp_path / "cand*.txt")]) == EXIT_OK
    assert "Baseline: 1 run(s)   Candidate: 1 run(s)" in capsys.readouterr().out


def test_unmatched_input_pattern_is_an_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["summary", str(tmp_path / "missing*.csv")]) == EXIT_USAGE
    assert "no files match this pattern" in capsys.readouterr().err
