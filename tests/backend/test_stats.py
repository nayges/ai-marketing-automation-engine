import math
import random

import pytest

from app.services import stats


def test_rate_is_exact_decimal():
    assert str(stats.rate(1, 3)) == "0.333333"
    assert str(stats.rate(2, 3)) == "0.666667"
    assert stats.rate(0, 0) is None


def test_wilson_reference_values():
    # Reference: Wilson 95% interval for 10/100 is about [0.0552, 0.1744] (Newcombe 1998, Table I style check)
    lo, hi = stats.wilson(10, 100)
    assert lo == pytest.approx(0.0552, abs=1e-4) and hi == pytest.approx(0.1744, abs=1e-4)
    lo, hi = stats.wilson(0, 20)
    assert lo == 0.0 and hi == pytest.approx(0.1611, abs=1e-4)
    assert stats.wilson(5, 0) is None
    with pytest.raises(ValueError):
        stats.wilson(5, 3)


def test_newcombe_reference():
    # Newcombe (1998) example: 56/70 vs 48/80 -> difference 0.2, hybrid score CI about [0.0524, 0.3339]
    d, lo, hi = stats.newcombe_diff(48, 80, 56, 70)
    assert d == pytest.approx(0.2) and lo == pytest.approx(0.0524, abs=1e-3) and hi == pytest.approx(0.3339, abs=1e-3)


def test_p_value_symmetry_and_range():
    p1 = stats.two_proportion_p(30, 1000, 45, 1000)
    p2 = stats.two_proportion_p(45, 1000, 30, 1000)
    assert p1 == pytest.approx(p2) and 0 < p1 < 1
    assert stats.two_proportion_p(0, 10, 0, 10) == 1.0


def test_verdicts():
    assert stats.compare((30, 900), (60, 1000), min_sample=1000)["verdict"] == "insufficient_data"
    assert stats.compare((300, 10000), (420, 10000), min_sample=1000)["verdict"] == "b_better"
    assert stats.compare((420, 10000), (300, 10000), min_sample=1000)["verdict"] == "a_better"
    assert stats.compare((300, 10000), (310, 10000), min_sample=1000)["verdict"] == "no_detectable_difference"


def test_unequal_samples_widen_interval():
    eq = stats.compare((300, 10000), (300, 10000), min_sample=1)["difference"]
    uneq = stats.compare((300, 10000), (30, 1000), min_sample=1)["difference"]
    assert (uneq["high"] - uneq["low"]) > (eq["high"] - eq["low"])
    assert stats.compare((300, 10000), (30, 1000), min_sample=1)["sample_ratio"] == 0.1


def test_wilson_coverage_simulation():
    """Coverage of 95% Wilson intervals over 2,000 simulated tests should be close to 95%."""
    rng = random.Random(7)
    hits = 0
    for _ in range(2000):
        n = rng.choice([200, 1000, 5000])
        p = rng.choice([0.005, 0.02, 0.05])
        s = rng.binomialvariate(n, p)
        lo, hi = stats.wilson(s, n)
        hits += lo <= p <= hi
    assert 0.93 <= hits / 2000 <= 0.97


def test_z_value():
    assert stats.z_for(0.95) == pytest.approx(1.959964, abs=1e-6)
    assert math.isclose(stats.z_for(0.9), 1.644854, abs_tol=1e-6)
