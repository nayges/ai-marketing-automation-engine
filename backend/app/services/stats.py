"""Rates and uncertainty for A/B analysis. Pure functions, standard library only.

* Rates are computed exactly with Decimal (ROUND_HALF_UP to 6 places) for display and dashboards.
* Intervals: Wilson score interval for one proportion; Newcombe's hybrid score interval (method 10) for the difference
  of two independent proportions — both behave well for small counts and unequal sample sizes.
* Test: two-sided two-proportion z-test with pooled variance (p-value reported for reference; the decision uses the interval).
"""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal
from statistics import NormalDist


def rate(successes: int, trials: int) -> Decimal | None:
    if trials <= 0:
        return None
    return (Decimal(successes) / Decimal(trials)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def z_for(confidence: float) -> float:
    return NormalDist().inv_cdf(1 - (1 - confidence) / 2)


def wilson(successes: int, trials: int, confidence: float = 0.95) -> tuple[float, float] | None:
    if trials <= 0:
        return None
    if not 0 <= successes <= trials:
        raise ValueError("successes must be between 0 and trials")
    z = z_for(confidence)
    p = successes / trials
    denom = 1 + z * z / trials
    centre = (p + z * z / (2 * trials)) / denom
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denom
    low = 0.0 if successes == 0 else max(0.0, centre - half)  # exact bounds at the edges (avoid 1e-17 float noise)
    high = 1.0 if successes == trials else min(1.0, centre + half)
    return low, high


def newcombe_diff(s1: int, n1: int, s2: int, n2: int, confidence: float = 0.95) -> tuple[float, float, float] | None:
    """Difference p2 - p1 with Newcombe's hybrid score interval. Returns (diff, low, high)."""
    if n1 <= 0 or n2 <= 0:
        return None
    p1, p2 = s1 / n1, s2 / n2
    l1, u1 = wilson(s1, n1, confidence)
    l2, u2 = wilson(s2, n2, confidence)
    d = p2 - p1
    low = d - math.sqrt((p2 - l2) ** 2 + (u1 - p1) ** 2)
    high = d + math.sqrt((u2 - p2) ** 2 + (p1 - l1) ** 2)
    return d, low, high


def two_proportion_p(s1: int, n1: int, s2: int, n2: int) -> float | None:
    if n1 <= 0 or n2 <= 0:
        return None
    pooled = (s1 + s2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    z = (s2 / n2 - s1 / n1) / se
    return math.erfc(abs(z) / math.sqrt(2))


def compare(a: tuple[int, int], b: tuple[int, int], *, min_sample: int, confidence: float = 0.95) -> dict:
    """a, b = (successes, trials). Verdicts: insufficient_data | b_better | a_better | no_detectable_difference."""
    (sa, na), (sb, nb) = a, b
    res = {
        "a": {"successes": sa, "trials": na, "rate": str(rate(sa, na)) if na else None, "interval": wilson(sa, na, confidence)},
        "b": {"successes": sb, "trials": nb, "rate": str(rate(sb, nb)) if nb else None, "interval": wilson(sb, nb, confidence)},
        "confidence": confidence, "min_sample": min_sample,
        "sample_ratio": round(nb / na, 3) if na else None,
    }
    diff = newcombe_diff(sa, na, sb, nb, confidence)
    res["difference"] = None if diff is None else {"b_minus_a": diff[0], "low": diff[1], "high": diff[2],
                                                    "relative_lift": (diff[0] / (sa / na)) if na and sa else None}
    res["p_value"] = two_proportion_p(sa, na, sb, nb)
    if na < min_sample or nb < min_sample:
        res["verdict"] = "insufficient_data"
        res["explanation"] = f"Each variant needs at least {min_sample} trials before a decision (A has {na}, B has {nb})."
    elif diff[1] > 0:
        res["verdict"] = "b_better"
        res["explanation"] = f"The {int(confidence * 100)}% interval for B − A is entirely above zero."
    elif diff[2] < 0:
        res["verdict"] = "a_better"
        res["explanation"] = f"The {int(confidence * 100)}% interval for B − A is entirely below zero."
    else:
        res["verdict"] = "no_detectable_difference"
        res["explanation"] = f"The {int(confidence * 100)}% interval for B − A includes zero; the data cannot tell the variants apart."
    return res
