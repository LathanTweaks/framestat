from __future__ import annotations

import random
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


def write_plain(path: Path, values: list[float]) -> Path:
    path.write_text("\n".join(f"{v:.4f}" for v in values) + "\n", encoding="utf-8")
    return path


def synthetic_run(mean_ms: float, frames: int = 2000, seed: int = 0, jitter: float = 0.5) -> list[float]:
    rng = random.Random(seed)
    return [max(0.5, rng.gauss(mean_ms, jitter)) for _ in range(frames)]
