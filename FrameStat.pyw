"""Double-click this file from a source checkout to open the desktop app."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from framestat.desktop import main  # noqa: E402

raise SystemExit(main())
