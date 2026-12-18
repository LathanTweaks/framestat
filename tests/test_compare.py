from __future__ import annotations

import random

import pytest

from framestat.compare import (
    IMPROVED,
    NO_CHANGE,
    NOT_ENOUGH,
    REGRESSED,
    compare,
    compare_metric,
    min_achievable_p,
    permutation_p_value,
    runs_needed,
)
from framestat.metrics import RunMetrics


def run(avg_fps: float, p99: float = 20.0, label: str = "r") -> RunMetrics:
    return RunMetrics(
        label=label,
        frames=1000,
        duration_s=10.0,
        avg_fps=avg_fps,
        low1_fps=avg_fps * 0.7,
        low01_fps=avg_fps * 0.6,
        p1_fps=1000 / p99,
        median_ms=1000 / avg_fps,
        p99_ms=p99,
        max_ms=p99 * 2,
        stutter_frames=1,
        stutter_pct=0.1,
    )


def test_min_achievable_p() -> None:
    assert min_achievable_p(3, 3) == pytest.approx(0.1)
    assert min_achievable_p(5, 5) == pytest.approx(2 / 252)
    assert runs_needed(0.05) == 4


def test_three_vs_three_cannot_reach_significance() -> None:
    base = [run(100), run(101), run(99)]
    cand = [run(120), run(121), run(119)]
    result = compare_metric("avg_fps", base, cand)
    assert result.verdict == NOT_ENOUGH
    assert "at least 4 runs" in result.note
    assert result.change_pct == pytest.approx(20.0)


def test_clear_improvement() -> None:
    base = [run(f) for f in (100, 101, 99, 100.5, 99.5)]
    cand = [run(f) for f in (110, 111, 109, 110.5, 109.5)]
    result = compare_metric("avg_fps", base, cand)
    assert result.verdict == IMPROVED
    assert result.p_value is not None and result.p_value < 0.01
    assert result.ci_low_pct is not None and result.ci_low_pct > 8
    assert result.ci_high_pct is not None and result.ci_high_pct < 12


def test_lower_is_better_metric_regression() -> None:
    base = [run(100, p99=p) for p in (20, 20.2, 19.8, 20.1, 19.9)]
    cand = [run(100, p99=p) for p in (25, 25.2, 24.8, 25.1, 24.9)]
    assert compare_metric("p99_ms", base, cand).verdict == REGRESSED


def test_noise_is_not_a_change() -> None:
    rng = random.Random(1)
    base = [run(100 + rng.gauss(0, 3)) for _ in range(6)]
    cand = [run(100 + rng.gauss(0, 3)) for _ in range(6)]
    assert compare_metric("avg_fps", base, cand).verdict == NO_CHANGE


def test_tiny_but_significant_change_respects_min_effect() -> None:
    base = [run(100 + i * 0.001) for i in range(6)]
    cand = [run(100.5 + i * 0.001) for i in range(6)]
    assert compare_metric("avg_fps", base, cand, min_effect_pct=1.0).verdict == NO_CHANGE
    assert compare_metric("avg_fps", base, cand, min_effect_pct=0.1).verdict == IMPROVED


def test_results_are_reproducible_with_seed() -> None:
    base = [run(f) for f in (100, 103, 98, 101, 99)]
    cand = [run(f) for f in (104, 106, 101, 105, 102)]
    a = compare_metric("avg_fps", base, cand, seed=7)
    b = compare_metric("avg_fps", base, cand, seed=7)
    assert a == b


def test_exact_permutation_known_value() -> None:
    # 4 vs 4 completely separated groups: 2 of 70 arrangements are as extreme.
    p = permutation_p_value([1, 2, 3, 4], [11, 12, 13, 14], random.Random(0))
    assert p == pytest.approx(2 / 70)


def test_monte_carlo_path_for_large_groups() -> None:
    a = [float(i) for i in range(20)]
    b = [float(i) + 30 for i in range(20)]
    p = permutation_p_value(a, b, random.Random(0))
    assert p < 0.001


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [({"alpha": 0}, "alpha"), ({"alpha": 1.5}, "alpha"), ({"min_effect_pct": -1}, "min effect")],
)
def test_parameter_validation(kwargs: dict[str, float], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        compare_metric("avg_fps", [run(1)], [run(2)], **kwargs)  # type: ignore[arg-type]


def test_unknown_metric() -> None:
    with pytest.raises(KeyError):
        compare([run(1)], [run(2)], ["nope"])


def test_exact_alpha_boundary_is_significant() -> None:
    base = [run(fps) for fps in (90, 91, 92, 93)]
    candidate = [run(fps) for fps in (101, 102, 103, 104)]
    alpha = min_achievable_p(len(base), len(candidate))
    result = compare_metric("avg_fps", base, candidate, alpha=alpha)
    assert result.p_value == alpha
    assert result.verdict == IMPROVED


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_non_finite_min_effect_is_rejected(value: float) -> None:
    with pytest.raises(ValueError, match="min effect must be finite"):
        compare_metric("avg_fps", [run(100)], [run(110)], min_effect_pct=value)
