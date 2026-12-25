from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from .conftest import write_plain


def test_desktop_window_analyzes_and_exports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tk = pytest.importorskip("tkinter")
    from framestat import gui

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("No graphical display is available")
    try:
        root.withdraw()
        window = gui.FrameStatWindow(root)
        baseline = write_plain(tmp_path / "before.csv", [10.0] * 80)
        candidate = write_plain(tmp_path / "after.csv", [12.0] * 80)

        monkeypatch.setattr(gui.filedialog, "askopenfilenames", lambda **kwargs: (str(baseline),))
        window.base_buttons[0].invoke()
        window.mode_buttons[1].invoke()
        monkeypatch.setattr(gui.filedialog, "askopenfilenames", lambda **kwargs: (str(candidate),))
        window.cand_buttons[0].invoke()
        window.go.invoke()
        deadline = time.monotonic() + 5
        while window.busy and time.monotonic() < deadline:
            root.update()
            time.sleep(0.01)
        assert not window.busy
        assert window.result is not None
        assert "Baseline: 1 run(s)" in window.result.text
        assert len(window.table.get_children()) == 4

        export = tmp_path / "result.json"
        monkeypatch.setattr(gui.filedialog, "asksaveasfilename", lambda **kwargs: str(export))
        window.export_buttons[1].invoke()
        assert json.loads(export.read_text())["runs"][0]["frames"] == 80
        original = baseline.read_bytes()
        errors = []
        monkeypatch.setattr(gui.messagebox, "showerror", lambda *args, **kwargs: errors.append(args))
        monkeypatch.setattr(gui.filedialog, "asksaveasfilename", lambda **kwargs: str(baseline))
        window.export_buttons[1].invoke()
        assert errors and baseline.read_bytes() == original
        window.trim_start.set("1")
        assert window.result is None
        assert not window.table.get_children()
    finally:
        root.destroy()
