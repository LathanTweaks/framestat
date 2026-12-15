"""Write synthetic before/after frame-time runs for trying FrameStat.

These files are generated, not captured from a game. They imitate a
~110 FPS baseline and a candidate that is about 5% faster, with occasional
spikes, so you can see what the report looks like:

    python examples/make_demo_runs.py demo
    framestat compare -b demo/before_*.csv -c demo/after_*.csv --html demo/report.html
"""

from __future__ import annotations

import random
import sys
from pathlib import Path


def run(mean_ms: float, seed: int, frames: int = 6000) -> list[float]:
    rng = random.Random(seed)
    scene = 1.0
    values = []
    for i in range(frames):
        if i % 600 == 0:
            scene = rng.uniform(0.9, 1.1)  # a heavier or lighter part of the level
        value = rng.gauss(mean_ms * scene, mean_ms * 0.04)
        if rng.random() < 0.004:
            value *= rng.uniform(2.5, 4.0)  # a hitch
        values.append(max(1.0, value))
    return values


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "demo")
    out.mkdir(parents=True, exist_ok=True)
    for i in range(5):
        for name, mean in (("before", 9.1), ("after", 8.65)):
            path = out / f"{name}_{i + 1}.csv"
            rows = "\n".join(f"{v:.4f}" for v in run(mean, seed=(1000 if name == "before" else 2000) + i))
            path.write_text("MsBetweenPresents\n" + rows + "\n", encoding="utf-8")
    print(f"wrote 10 synthetic runs to {out}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
