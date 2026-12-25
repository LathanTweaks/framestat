"""Statistically honest comparison of two groups of runs.

Frames inside one run are strongly correlated (a heavy scene stays heavy for
seconds), so treating every frame as an independent sample produces wildly
over-confident results. FrameStat therefore uses the *run* as the unit of
analysis: each run is reduced to one number per metric, and the two groups of
numbers are compared with

* an exact two-sided permutation test on the difference of means (Monte
  Carlo when there are too many arrangements), and
* a percentile bootstrap confidence interval for the percentage change,
  resampling runs within each group.

With fewer than ``MIN_RUNS`` runs per side no verdict is given, because two
single runs cannot separate a real change from run-to-run noise.
"""

from __future__ import annotations

import itertools
import math
import random
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from .metrics import METRICS, RunMetrics

MIN_RUNS = 3
EXACT_PERMUTATION_LIMIT = 50_000
MONTE_CARLO_PERMUTATIONS = 20_000
BOOTSTRAP_ITERATIONS = 10_000

IMPROVED = "improved"
REGRESSED = "regressed"
NO_CHANGE = "no detectable change"
NOT_ENOUGH = "not enough runs"


@dataclass(frozen=True)
class MetricComparison:
    metric: str
    label: str
    unit: str
    higher_is_better: bool
    baseline: tuple[float, ...]
    candidate: tuple[float, ...]
    baseline_mean: float
    candidate_mean: float
    change_pct: float
    ci_low_pct: float | None
    ci_high_pct: float | None
    p_value: float | None
    baseline_cv_pct: float | None
    candidate_cv_pct: float | None
    verdict: str
    note: str = ""


def _mean(values: Sequence[float]) -> float:
    return math.fsum(values) / len(values)


def _cv_pct(values: Sequence[float]) -> float | None:
    if len(values) < 2:
        return None
    mean = _mean(values)
    if mean == 0:
        return None
    return 100.0 * statistics.stdev(values) / abs(mean)


def min_achievable_p(n_a: int, n_b: int) -> float:
    """Smallest two-sided p-value a permutation test can return for these sizes."""
    if n_a < 1 or n_b < 1:
        return 1.0
    arrangements = math.comb(n_a + n_b, n_a)
    extremes = 2 if n_a == n_b else 1
    return min(1.0, extremes / arrangements)


def runs_needed(alpha: float) -> int:
    """Smallest equal group size whose permutation test can reach ``alpha``."""
    n = MIN_RUNS
    while min_achievable_p(n, n) > alpha and n < 50:
        n += 1
    return n


def permutation_p_value(a: Sequence[float], b: Sequence[float], rng: random.Random) -> float:
    """Two-sided permutation test p-value for a difference in means."""
    pooled = list(a) + list(b)
    n_a = len(a)
    observed = abs(_mean(b) - _mean(a))
    total = math.fsum(pooled)
    tolerance = 1e-12 * max(1.0, abs(observed))

    def extreme(group_a_sum: float) -> bool:
        mean_a = group_a_sum / n_a
        mean_b = (total - group_a_sum) / (len(pooled) - n_a)
        return abs(mean_b - mean_a) >= observed - tolerance

    if math.comb(len(pooled), n_a) <= EXACT_PERMUTATION_LIMIT:
        hits = 0
        count = 0
        for combo in itertools.combinations(range(len(pooled)), n_a):
            count += 1
            if extreme(math.fsum(pooled[i] for i in combo)):
                hits += 1
        return hits / count

    hits = 1  # include the observed arrangement (avoids p = 0)
    for _ in range(MONTE_CARLO_PERMUTATIONS):
        sample = rng.sample(pooled, n_a)
        if extreme(math.fsum(sample)):
            hits += 1
    return hits / (MONTE_CARLO_PERMUTATIONS + 1)


def bootstrap_ci_pct(
    a: Sequence[float], b: Sequence[float], rng: random.Random, confidence: float = 0.95
) -> tuple[float, float]:
    """Percentile bootstrap CI for 100 * (mean(b) - mean(a)) / mean(a)."""
    changes: list[float] = []
    for _ in range(BOOTSTRAP_ITERATIONS):
        ra = [a[rng.randrange(len(a))] for _ in a]
        rb = [b[rng.randrange(len(b))] for _ in b]
        mean_a = _mean(ra)
        if mean_a == 0:
            continue
        changes.append(100.0 * (_mean(rb) - mean_a) / mean_a)
    if not changes:
        return (math.nan, math.nan)
    changes.sort()
    tail = (1 - confidence) / 2
    lo = changes[math.floor(tail * (len(changes) - 1))]
    hi = changes[math.ceil((1 - tail) * (len(changes) - 1))]
    return (lo, hi)


def compare_metric(
    metric: str,
    baseline: Sequence[RunMetrics],
    candidate: Sequence[RunMetrics],
    *,
    alpha: float = 0.05,
    min_effect_pct: float = 1.0,
    seed: int = 0,
) -> MetricComparison:
    if metric not in METRICS:
        raise KeyError(f"unknown metric {metric!r}; choose from {', '.join(METRICS)}")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1")
    if not math.isfinite(min_effect_pct) or min_effect_pct < 0:
        raise ValueError("min effect must be finite and nonnegative")
    if not baseline or not candidate:
        raise ValueError("both groups need at least one run")
    label, unit, higher_is_better = METRICS[metric]
    a = [r.get(metric) for r in baseline]
    b = [r.get(metric) for r in candidate]
    mean_a, mean_b = _mean(a), _mean(b)
    change = (0.0 if mean_b == 0 else math.inf) if mean_a == 0 else 100.0 * (mean_b - mean_a) / abs(mean_a)

    rng = random.Random(seed)
    note = ""
    smallest_p = min_achievable_p(len(a), len(b))
    if len(a) < MIN_RUNS or len(b) < MIN_RUNS or smallest_p > alpha:
        p_value = None
        ci: tuple[float | None, float | None] = (None, None)
        verdict = NOT_ENOUGH
        note = (
            f"{len(a)} vs {len(b)} runs cannot show a significant change at alpha={alpha:g} "
            f"(smallest possible p = {smallest_p:.3f}). Record at least "
            f"{runs_needed(alpha)} runs on each side."
        )
    else:
        p_value = permutation_p_value(a, b, rng)
        if mean_a == 0:
            ci = (None, None)
            note = "Baseline mean is zero; a percentage confidence interval is undefined."
            if mean_b != 0:
                note += " Relative change is undefined; the verdict uses the absolute difference."
        else:
            ci_lo, ci_hi = bootstrap_ci_pct(a, b, rng)
            ci = (ci_lo, ci_hi)
        if p_value <= alpha and change != 0 and abs(change) >= min_effect_pct:
            better = (change > 0) == higher_is_better
            verdict = IMPROVED if better else REGRESSED
        else:
            verdict = NO_CHANGE

    if mean_a == 0 and mean_b != 0 and verdict == NOT_ENOUGH:
        note += " Relative change is undefined because the baseline mean is zero."

    return MetricComparison(
        metric=metric,
        label=label,
        unit=unit,
        higher_is_better=higher_is_better,
        baseline=tuple(a),
        candidate=tuple(b),
        baseline_mean=mean_a,
        candidate_mean=mean_b,
        change_pct=change,
        ci_low_pct=ci[0],
        ci_high_pct=ci[1],
        p_value=p_value,
        baseline_cv_pct=_cv_pct(a),
        candidate_cv_pct=_cv_pct(b),
        verdict=verdict,
        note=note,
    )


def compare(
    baseline: Sequence[RunMetrics],
    candidate: Sequence[RunMetrics],
    metrics: Sequence[str],
    *,
    alpha: float = 0.05,
    min_effect_pct: float = 1.0,
    seed: int = 0,
) -> list[MetricComparison]:
    return [
        compare_metric(m, baseline, candidate, alpha=alpha, min_effect_pct=min_effect_pct, seed=seed)
        for m in metrics
    ]
