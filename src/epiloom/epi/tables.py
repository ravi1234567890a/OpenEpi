"""Two-by-two tables: the arithmetic behind most outbreak investigations and cohort or case-control
studies, with the estimates and tests an epidemiologist expects to see next to each other.

Layout throughout (rows are exposure, columns are outcome)::

                    ill     not ill
    exposed          a         b
    not exposed      c         d
"""

from __future__ import annotations

import math

import numpy as np
from scipy import stats
from scipy.stats.contingency import odds_ratio as _scipy_or


def _z(level: float) -> float:
    return float(stats.norm.ppf(0.5 + level / 2))


def _cells(a, b, c, d) -> tuple[int, int, int, int]:
    cells = []
    for name, v in zip("abcd", (a, b, c, d), strict=True):
        if v is None or not float(v).is_integer() or v < 0:
            raise ValueError(f"Cell {name} must be a whole number of people, zero or more.")
        cells.append(int(v))
    if sum(cells) == 0:
        raise ValueError("The table is empty.")
    return tuple(cells)


def _mid_p(a: int, n1: int, m1: int, n: int) -> float:
    """Two-sided mid-p exact test: twice the smaller tail, with half the observed table counted."""
    dist = stats.hypergeom(n, m1, n1)  # draws n1 from n with m1 "ill"
    p_obs = dist.pmf(a)
    lower = dist.cdf(a) - 0.5 * p_obs
    upper = dist.sf(a - 1) - 0.5 * p_obs
    return float(min(1.0, 2 * min(lower, upper)))


def _ratio_ci(est: float, se_log: float, z: float) -> tuple[float, float]:
    return math.exp(math.log(est) - z * se_log), math.exp(math.log(est) + z * se_log)


def two_by_two(a, b, c, d, design: str = "cohort", level: float = 0.95) -> dict:
    """Every standard measure for one table.

    ``design`` is "cohort" (or outbreak among a known group) when risks can be worked out, or
    "case_control" when the numbers of ill and well people were chosen by the investigator, in
    which case only the odds ratio means anything.
    """
    if design not in ("cohort", "case_control"):
        raise ValueError("Design must be 'cohort' or 'case_control'.")
    if not 0.5 <= level < 1:
        raise ValueError("The confidence level must be between 0.5 and 0.999.")
    a, b, c, d = _cells(a, b, c, d)
    z = _z(level)
    n1, n0, m1, m0, n = a + b, c + d, a + c, b + d, a + b + c + d
    notes: list[str] = []
    out: dict = {"cells": {"a": a, "b": b, "c": c, "d": d},
                 "totals": {"exposed": n1, "unexposed": n0, "ill": m1, "well": m0, "all": n},
                 "design": design, "level": level, "notes": notes}

    # Odds ratio: the sample (cross-product) value with the Woolf interval, and the exact conditional
    # estimate, which stays sensible when a cell is zero.
    zero = 0 in (a, b, c, d)
    if zero:
        notes.append("A cell is zero, so the sample odds ratio is unstable. Its interval uses 0.5 "
                     "added to every cell, and the exact estimate below is more reliable.")
    aa, bb, cc, dd = (x + 0.5 for x in (a, b, c, d)) if zero else (a, b, c, d)
    or_sample = (a * d) / (b * c) if b * c > 0 else (math.inf if a * d > 0 else math.nan)
    or_adj = aa * dd / (bb * cc)
    lo, hi = _ratio_ci(or_adj, math.sqrt(1 / aa + 1 / bb + 1 / cc + 1 / dd), z)
    out["odds_ratio"] = {"estimate": or_sample, "low": lo, "high": hi}
    try:
        res = _scipy_or([[a, b], [c, d]], kind="conditional")
        ci = res.confidence_interval(level)
        out["odds_ratio_exact"] = {"estimate": float(res.statistic), "low": float(ci.low),
                                   "high": float(ci.high)}
    except (ValueError, FloatingPointError):
        out["odds_ratio_exact"] = None

    # Tests.
    expected = np.outer([n1, n0], [m1, m0]) / n
    chi = stats.chi2_contingency([[a, b], [c, d]], correction=False) if 0 not in (n1, n0, m1, m0) \
        else None
    yates = stats.chi2_contingency([[a, b], [c, d]], correction=True) if chi is not None else None
    fisher = stats.fisher_exact([[a, b], [c, d]])[1] if chi is not None else None
    out["tests"] = {
        "chi_square": None if chi is None else {"statistic": float(chi[0]), "p": float(chi[1])},
        "chi_square_yates": None if yates is None else {"statistic": float(yates[0]), "p": float(yates[1])},
        "fisher_exact_p": None if fisher is None else float(fisher),
        "mid_p_exact_p": None if chi is None else _mid_p(a, n1, m1, n),
        "smallest_expected": float(expected.min()),
    }
    if chi is None:
        notes.append("One row or column is empty, so no test can be done.")
    elif expected.min() < 5:
        notes.append("An expected count is below 5, so use the exact (Fisher or mid-p) test rather "
                     "than the chi-square.")

    if design == "case_control":
        notes.append("Case-control design: only the odds ratio is meaningful. Risks, risk ratio and "
                     "risk difference are not reported.")
        out["risk"] = None
        return out

    r1 = a / n1 if n1 else math.nan
    r0 = c / n0 if n0 else math.nan
    out["risk"] = {"exposed": r1, "unexposed": r0, "overall": m1 / n}
    out["risk"]["exposed_ci"] = _wilson(a, n1, level)
    out["risk"]["unexposed_ci"] = _wilson(c, n0, level)
    # Risk ratio with the usual log interval; undefined when nobody in one group is ill.
    if n1 and n0 and a > 0 and c > 0:
        rr = r1 / r0
        se = math.sqrt(1 / a - 1 / n1 + 1 / c - 1 / n0)
        lo, hi = _ratio_ci(rr, se, z)
        out["risk_ratio"] = {"estimate": rr, "low": lo, "high": hi}
    elif n1 and n0 and a > 0 and c == 0:
        out["risk_ratio"] = {"estimate": math.inf, "low": None, "high": None}
        notes.append("Nobody unexposed is ill, so the risk ratio is infinite; report the exact odds "
                     "ratio and the risk difference instead.")
    else:
        out["risk_ratio"] = None
    if n1 and n0:
        rd = r1 - r0
        se = math.sqrt(r1 * (1 - r1) / n1 + r0 * (1 - r0) / n0)
        out["risk_difference"] = {"estimate": rd, "low": rd - z * se, "high": rd + z * se}
        out["attributable"] = {
            "fraction_among_exposed": (1 - r0 / r1) if r1 > 0 else None,
            "population_fraction": ((m1 / n) - r0) / (m1 / n) if m1 > 0 else None,
            "number_needed_to_harm": (1 / rd) if rd != 0 else None,
        }
    return out


def _wilson(k: int, n: int, level: float = 0.95) -> list[float] | None:
    if n == 0:
        return None
    z = _z(level)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, centre - half), min(1.0, centre + half)]


def wilson(k: int, n: int, level: float = 0.95) -> list[float] | None:
    return _wilson(k, n, level)


def vaccine_effectiveness(a, b, c, d, design: str = "cohort", level: float = 0.95) -> dict:
    """Vaccine effectiveness from a table whose exposure is *vaccinated*.

    One minus the risk ratio in a cohort, or one minus the odds ratio in a case-control or
    test-negative study. The interval is the same transformed.
    """
    t = two_by_two(a, b, c, d, design, level)
    key = "risk_ratio" if design == "cohort" else "odds_ratio"
    m = t.get(key)
    if not m or m["estimate"] is None or not math.isfinite(m["estimate"]):
        raise ValueError("The effectiveness cannot be worked out from this table: no comparison can "
                         "be made when a group has no ill people.")
    ve = {"estimate": 1 - m["estimate"],
          "low": None if m["high"] is None else 1 - m["high"],
          "high": None if m["low"] is None else 1 - m["low"]}
    return {"measure": "risk ratio" if design == "cohort" else "odds ratio", "effectiveness": ve,
            "table": t}


def mantel_haenszel(tables: list[list[int]], level: float = 0.95) -> dict:
    """Combine tables from several strata (age groups, sites, a second exposure) into one adjusted
    odds ratio and risk ratio, test whether the strata really agree, and compare with the crude
    result so that confounding is visible.
    """
    if len(tables) < 2:
        raise ValueError("Give at least two strata.")
    arr = np.array([_cells(*t) for t in tables], dtype=float)
    a, b, c, d = arr.T
    n = arr.sum(axis=1)
    n1, n0, m1, m0 = a + b, c + d, a + c, b + d
    z = _z(level)
    usable = n > 0
    notes: list[str] = []

    r_sum = float(np.sum(a * d / np.where(n > 0, n, 1)))
    s_sum = float(np.sum(b * c / np.where(n > 0, n, 1)))
    if s_sum == 0 or r_sum == 0:
        raise ValueError("No stratum has both an exposed ill and an unexposed well person (or the "
                         "reverse), so the Mantel-Haenszel odds ratio cannot be worked out.")
    or_mh = r_sum / s_sum
    p = (a + d) / n
    q = (b + c) / n
    rr_i, ss_i = a * d / n, b * c / n
    var_log = (np.sum(p * rr_i) / (2 * r_sum**2) + np.sum(p * ss_i + q * rr_i) / (2 * r_sum * s_sum)
               + np.sum(q * ss_i) / (2 * s_sum**2))
    or_ci = _ratio_ci(or_mh, math.sqrt(float(var_log)), z)

    # Risk ratio (Greenland and Robins variance).
    num = float(np.sum(a * n0 / n))
    den = float(np.sum(c * n1 / n))
    rr_mh = None
    if num > 0 and den > 0:
        rr_est = num / den
        v = float(np.sum((n1 * n0 * m1 - a * c * n) / n**2)) / (num * den)
        rr_mh = {"estimate": rr_est, "low": _ratio_ci(rr_est, math.sqrt(v), z)[0],
                 "high": _ratio_ci(rr_est, math.sqrt(v), z)[1]}

    # Mantel-Haenszel test of no association, with and without the continuity correction.
    e = n1 * m1 / n
    var_i = np.where(n > 1, n1 * n0 * m1 * m0 / (n**2 * np.maximum(n - 1, 1)), 0.0)
    delta = abs(float(np.sum(a - e)))
    vtot = float(np.sum(var_i))
    chi = delta**2 / vtot if vtot > 0 else None
    chi_corrected = max(delta - 0.5, 0.0) ** 2 / vtot if vtot > 0 else None

    # Breslow-Day test that the odds ratio is the same in every stratum, with Tarone's correction.
    xs, vs, keep = [], [], []
    for i in range(len(a)):
        if not usable[i] or m1[i] == 0 or m0[i] == 0 or n1[i] == 0 or n0[i] == 0:
            continue
        lo, hi = max(0.0, m1[i] - n0[i]), min(n1[i], m1[i])
        if or_mh == 1:
            x = n1[i] * m1[i] / n[i]
        else:
            qa, qb, qc = 1 - or_mh, n0[i] - m1[i] + or_mh * (n1[i] + m1[i]), -or_mh * n1[i] * m1[i]
            disc = math.sqrt(max(qb * qb - 4 * qa * qc, 0.0))
            roots = [(-qb + disc) / (2 * qa), (-qb - disc) / (2 * qa)]
            x = next((r for r in roots if lo - 1e-9 <= r <= hi + 1e-9), None)
            if x is None:
                continue
        vi = 1 / (1 / x + 1 / (n1[i] - x) + 1 / (m1[i] - x) + 1 / (n0[i] - m1[i] + x)) \
            if min(x, n1[i] - x, m1[i] - x, n0[i] - m1[i] + x) > 1e-9 else None
        if vi is None:
            continue
        xs.append((a[i], x))
        vs.append(vi)
        keep.append(i)
    bd = None
    if len(keep) >= 2:
        diffs = np.array([ai - xi for ai, xi in xs])
        stat = float(np.sum(diffs**2 / np.array(vs)) - np.sum(diffs) ** 2 / np.sum(vs))
        df = len(keep) - 1
        bd = {"statistic": stat, "df": df, "p": float(stats.chi2.sf(stat, df))}
    else:
        notes.append("Fewer than two strata have enough data to test whether they agree.")

    cr = two_by_two(int(a.sum()), int(b.sum()), int(c.sum()), int(d.sum()), level=level)
    crude_or = cr["odds_ratio"]["estimate"]
    change = (crude_or - or_mh) / or_mh * 100 if math.isfinite(crude_or) else None
    if bd and bd["p"] < 0.05:
        notes.append("The strata disagree (Breslow-Day p < 0.05). A single adjusted ratio hides "
                     "that: report the stratum-specific ratios as well.")
    if change is not None and abs(change) >= 10:
        notes.append(f"The crude odds ratio differs from the adjusted one by {abs(change):.0f}%, "
                     "which is the usual sign of confounding by the stratifying variable.")
    strata = []
    for i in range(len(a)):
        t = two_by_two(int(a[i]), int(b[i]), int(c[i]), int(d[i]), level=level)
        strata.append({"cells": t["cells"], "odds_ratio": t["odds_ratio"],
                       "risk_ratio": t.get("risk_ratio"), "risk": t["risk"]})
    return {
        "odds_ratio": {"estimate": or_mh, "low": or_ci[0], "high": or_ci[1]},
        "risk_ratio": rr_mh,
        "test_of_association": None if chi is None else {
            "statistic": chi, "p": float(stats.chi2.sf(chi, 1)),
            "statistic_corrected": chi_corrected, "p_corrected": float(stats.chi2.sf(chi_corrected, 1))},
        "test_of_homogeneity": bd,
        "crude": {"odds_ratio": cr["odds_ratio"], "risk_ratio": cr.get("risk_ratio")},
        "percent_change_crude_to_adjusted": change,
        "strata": strata, "notes": notes, "level": level,
    }
