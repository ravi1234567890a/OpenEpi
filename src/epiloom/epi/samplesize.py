"""Sample size, power and outbreak thresholds."""

from __future__ import annotations

import math

from scipy import stats


def _z(p):
    return float(stats.norm.ppf(p))


def survey_proportion(p: float = 0.5, margin: float = 0.05, level: float = 0.95,
                      population: float | None = None, design_effect: float = 1.0) -> dict:
    """People to survey to estimate a proportion within a margin of error."""
    if not 0 < p < 1:
        raise ValueError("The expected proportion must be between 0 and 1.")
    if not 0 < margin < 1:
        raise ValueError("The margin of error must be between 0 and 1.")
    if design_effect < 1:
        raise ValueError("The design effect is 1 or more (1 for simple random sampling).")
    z = _z(0.5 + level / 2)
    n0 = z * z * p * (1 - p) / margin ** 2
    n = n0 * design_effect
    if population:
        if population < 2:
            raise ValueError("The population must be at least 2.")
        n = n / (1 + (n - 1) / population)
    return {"n_exact": n, "n": math.ceil(n), "unadjusted": n0,
            "note": "Use 0.5 when the proportion is unknown; it gives the largest sample."}


def compare_proportions(p1: float, p2: float, power: float = 0.8, alpha: float = 0.05,
                        ratio: float = 1.0, continuity: bool = False) -> dict:
    """People per group to detect a difference between two proportions (two-sided)."""
    for v in (p1, p2):
        if not 0 < v < 1:
            raise ValueError("Proportions must be between 0 and 1.")
    if p1 == p2:
        raise ValueError("The two proportions are the same, so no sample size detects the difference.")
    if ratio <= 0:
        raise ValueError("The group size ratio must be positive.")
    za, zb = _z(1 - alpha / 2), _z(power)
    q = ratio
    pbar = (p1 + q * p2) / (1 + q)
    num = (za * math.sqrt((1 + 1 / q) * pbar * (1 - pbar)) +
           zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2) / q)) ** 2
    n1 = num / (p1 - p2) ** 2
    if continuity:
        n1 = n1 / 4 * (1 + math.sqrt(1 + 2 * (1 + 1 / q) / (n1 * abs(p1 - p2)))) ** 2
    return {"group1": math.ceil(n1), "group2": math.ceil(n1 * q), "total": math.ceil(n1) + math.ceil(n1 * q),
            "exact_group1": n1}


def cohort_risk_ratio(p0: float, rr: float, power: float = 0.8, alpha: float = 0.05, ratio: float = 1.0) -> dict:
    """Cohort size: unexposed attack rate p0, detect a risk ratio rr."""
    p1 = p0 * rr
    if p1 >= 1:
        raise ValueError("The exposed risk would be 1 or more. Lower the risk ratio or baseline risk.")
    return {**compare_proportions(p1, p0, power, alpha, ratio), "exposed_risk": p1}


def case_control(p0: float, odds_ratio: float, power: float = 0.8, alpha: float = 0.05,
                 controls_per_case: float = 1.0) -> dict:
    """Cases needed, p0 being the exposure frequency among controls."""
    if not 0 < p0 < 1:
        raise ValueError("Exposure among controls must be between 0 and 1.")
    if odds_ratio <= 0 or odds_ratio == 1:
        raise ValueError("The odds ratio must be positive and not 1.")
    p1 = odds_ratio * p0 / (1 + p0 * (odds_ratio - 1))
    r = compare_proportions(p1, p0, power, alpha, controls_per_case)
    return {"cases": r["group1"], "controls": r["group2"], "total": r["total"],
            "exposure_among_cases": p1}


def power_for_proportions(p1: float, p2: float, n_per_group: int, alpha: float = 0.05) -> dict:
    if n_per_group < 2:
        raise ValueError("At least 2 people per group.")
    za = _z(1 - alpha / 2)
    pbar = (p1 + p2) / 2
    se0 = math.sqrt(2 * pbar * (1 - pbar) / n_per_group)
    se1 = math.sqrt((p1 * (1 - p1) + p2 * (1 - p2)) / n_per_group)
    power = float(stats.norm.cdf((abs(p1 - p2) - za * se0) / se1))
    return {"power": power}


def herd_immunity(r0: float, vaccine_efficacy: float = 1.0, ) -> dict:
    """Critical vaccination coverage (1 - 1/R0)/efficacy, and the final size of an unmitigated outbreak."""
    if r0 <= 0:
        raise ValueError("R0 must be positive.")
    if not 0 < vaccine_efficacy <= 1:
        raise ValueError("Vaccine efficacy must be above 0 and at most 1.")
    threshold = max(0.0, 1 - 1 / r0)
    cover = threshold / vaccine_efficacy
    out = {"immune_fraction_needed": threshold, "coverage_needed": cover,
           "achievable": cover <= 1, "final_size": final_size(r0)}
    if cover > 1:
        out["note"] = "Even vaccinating everyone cannot reach this threshold with this efficacy."
    return out


def final_size(r0: float) -> float:
    """Fraction ever infected in a closed homogeneous population: z = 1 - exp(-R0 z)."""
    if r0 <= 1:
        return 0.0
    z = 0.5
    for _ in range(200):
        z = 1 - math.exp(-r0 * z)
    return z
