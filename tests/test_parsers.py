from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from framestat.parsers import CaptureError, load, load_many


def test_presentmon_current_columns_skips_compositor(fixtures: Path) -> None:
    [cap] = load(fixtures / "presentmon_test_case_0.csv")
    assert cap.fmt == "presentmon-csv"
    assert cap.application == "Presenter.exe"
    assert cap.frames == 18
    assert any("dwm.exe" in n for n in cap.notes)


def test_app_filter_selects_compositor_when_asked(fixtures: Path) -> None:
    [cap] = load(fixtures / "presentmon_test_case_0.csv", app="DWM.EXE")
    assert cap.application == "dwm.exe"
    assert cap.frames == 197
    assert cap.frame_times_ms[0] == pytest.approx(16.4754)


def test_presentmon_v1_columns_match_current_format(fixtures: Path) -> None:
    [current] = load(fixtures / "presentmon_test_case_0.csv", app="dwm.exe")
    [v1] = load(fixtures / "presentmon_test_case_0_v1.csv", app="dwm.exe")
    # Same capture, same msBetweenPresents values for the first frames.
    assert v1.frame_times_ms[:5] == pytest.approx(current.frame_times_ms[:5])


def test_presentmon_v2_frametime_column(fixtures: Path) -> None:
    [cap] = load(fixtures / "presentmon_test_case_0_v2.csv", app="dwm.exe")
    assert cap.frame_times_ms[0] == pytest.approx(16.3893)
    assert cap.frames == 197


def test_unknown_app_is_an_error(fixtures: Path) -> None:
    with pytest.raises(CaptureError, match="no valid frames"):
        load(fixtures / "presentmon_test_case_0.csv", app="nothere.exe")


def test_na_and_invalid_values_are_skipped(tmp_path: Path) -> None:
    f = tmp_path / "pm.csv"
    f.write_text(
        "Application,ProcessID,MsBetweenPresents\n"
        "game.exe,1,16.6\ngame.exe,1,NA\ngame.exe,1,-3\ngame.exe,1,inf\ngame.exe,1,17.0\n",
        encoding="utf-8",
    )
    [cap] = load(f)
    assert cap.frame_times_ms == (16.6, 17.0)
    assert cap.skipped_rows == 3


def test_capframex_json_runs(tmp_path: Path) -> None:
    session = {
        "Hash": "x",
        "Info": {"ProcessName": "game.exe"},
        "Runs": [
            {"CaptureData": {"MsBetweenPresents": [10.0, 11.0, 12.0]}},
            {"CaptureData": {"MsBetweenPresents": [20.0, 21.0, None]}},
        ],
    }
    f = tmp_path / "CX_game.json"
    f.write_text(json.dumps(session), encoding="utf-8")
    caps = load(f)
    assert [c.label for c in caps] == ["CX_game.json#run1", "CX_game.json#run2"]
    assert caps[1].frame_times_ms == (20.0, 21.0)
    assert caps[1].skipped_rows == 1
    assert caps[0].application == "game.exe"


def test_gzip_input(tmp_path: Path) -> None:
    f = tmp_path / "run.csv.gz"
    f.write_bytes(gzip.compress(b"MsBetweenPresents\n16.0\n17.0\n"))
    [cap] = load(f)
    assert cap.frame_times_ms == (16.0, 17.0)


def test_mangohud_log(tmp_path: Path) -> None:
    # Header layout taken from MangoHud src/logging.cpp (writeFileHeaders).
    f = tmp_path / "game_2026-01-01_12-00-00.csv"
    f.write_text(
        "os,cpu,gpu,ram,kernel,driver,cpuscheduler\n"
        "Arch,Ryzen 7,RX 7800,32GB,6.12,Mesa,performance\n"
        "fps,frametime,cpu_load,cpu_power,gpu_load,cpu_temp,gpu_temp,gpu_core_clock,"
        "gpu_mem_clock,gpu_vram_used,gpu_power,ram_used,swap_used,process_rss,cpu_mhz,elapsed\n"
        "60,16.67,20,30,90,60,70,2000,1000,4,200,8,0,2,4000,16670000\n"
        "58,17.2,20,30,90,60,70,2000,1000,4,200,8,0,2,4000,33870000\n",
        encoding="utf-8",
    )
    [cap] = load(f)
    assert cap.fmt == "mangohud-csv"
    assert cap.frame_times_ms == (16.67, 17.2)
    assert any("log_interval" in n for n in cap.notes)


def test_plain_list_and_comments(tmp_path: Path) -> None:
    f = tmp_path / "ft.txt"
    f.write_text("# frame times\n16.6\n16.8\n\n33.3\n", encoding="utf-8")
    [cap] = load(f)
    assert cap.fmt == "plain"
    assert cap.frame_times_ms == (16.6, 16.8, 33.3)


def test_explicit_column(tmp_path: Path) -> None:
    f = tmp_path / "custom.csv"
    f.write_text("time,ft_ms\n0,10\n1,12\n", encoding="utf-8")
    [cap] = load(f, column="ft_ms")
    assert cap.frame_times_ms == (10.0, 12.0)
    with pytest.raises(CaptureError, match="no column named"):
        load(f, column="missing")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "no frame-time column"),
        ("hello\nworld\nthis is text\n", "no frame-time column"),
        ("{not json", "invalid JSON"),
        ('{"foo": 1}', "not a CapFrameX session"),
        ('{"Runs": [{"CaptureData": {}}]}', "no CaptureData.MsBetweenPresents"),
        ("MsBetweenPresents\nNA\nNA\n", "contains no valid frame times"),
    ],
)
def test_invalid_inputs(tmp_path: Path, content: str, message: str) -> None:
    f = tmp_path / "bad.csv"
    f.write_text(content, encoding="utf-8")
    with pytest.raises(CaptureError, match=message):
        load(f)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(CaptureError, match="file not found"):
        load(tmp_path / "nope.csv")


def test_size_limit(tmp_path: Path) -> None:
    f = tmp_path / "big.csv"
    f.write_text("MsBetweenPresents\n" + "16.6\n" * 100, encoding="utf-8")
    with pytest.raises(CaptureError, match="larger than"):
        load(f, max_bytes=50)


def test_gzip_bomb_limit(tmp_path: Path) -> None:
    f = tmp_path / "bomb.csv.gz"
    f.write_bytes(gzip.compress(b"MsBetweenPresents\n" + b"16.6\n" * 10_000))
    with pytest.raises(CaptureError, match="decompressed data exceeds"):
        load(f, max_bytes=1000)


def test_binary_garbage(tmp_path: Path) -> None:
    f = tmp_path / "garbage.bin"
    f.write_bytes(bytes([0xFF, 0xFE, 0x00, 0xD8]) * 10)
    with pytest.raises(CaptureError):
        load(f)


def test_load_many(fixtures: Path) -> None:
    caps = load_many(
        [fixtures / "presentmon_test_case_0.csv", fixtures / "presentmon_test_case_0_v1.csv"], app="dwm.exe"
    )
    assert len(caps) == 2


def test_truncated_gzip_reports_capture_error(tmp_path: Path) -> None:
    path = tmp_path / "truncated.csv.gz"
    path.write_bytes(gzip.compress(b"16.0\n17.0\n")[:-4])
    with pytest.raises(CaptureError, match="not a valid gzip"):
        load(path)
