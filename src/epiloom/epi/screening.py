"""Evaluating a diagnostic or screening test, and correcting prevalence for test error."""

from __future__ import annotations

import math

from scipy import stats

from .tables import wilson


def evaluate(tp: int, fp: int, fn: int, tn: int, level: float = 0.95) -> dict:
    """Sensitivity, specificity and predictive values from a 2x2 table of test against truth."""
    cells = [tp, fp, fn, tn]
    if any(c < 0 or int(c) != c for c in cells):
        raise ValueError("Counts must be whole numbers, 0 or more.")
    if sum(cells) == 0:
        raise ValueError("The table is empty.")
    diseased, healthy, pos, neg = tp + fn, fp + tn, tp + fp, fn + tn
    out = {"table": {"tp": tp, "fp": fp, "fn": fn, "tn": tn}, "level": level, "n": sum(cells),
           "prevalence_in_sample": (diseased / sum(cells)), "notes": []}

    def prop(k, n):
        return {"estimate": k / n, "ci": wilson(k, n, level), "k": k, "n": n} if n else None

    out["sensitivity"] = prop(tp, diseased)
    out["specificity"] = prop(tn, healthy)
    out["ppv"] = prop(tp, pos)
    out["npv"] = prop(tn, neg)
    out["accuracy"] = prop(tp + tn, sum(cells))
    if diseased and healthy:
        se, sp = tp / diseased, tn / healthy
        out["youden_j"] = se + sp - 1
        z = stats.norm.ppf(0.5 + level / 2)
        a, b, c, d = (x + 0.5 if 0 in (tp, fp, fn, tn) else x for x in (tp, fp, fn, tn))
        sen, spe = a / (a + c), d / (b + d)
        if spe < 1:
            lr = sen / (1 - spe)
            se_ln = math.sqrt((1 - sen) / (sen * (a + c)) + spe / ((1 - spe) * (b + d)))
            out["lr_positive"] = {"estimate": lr, "ci": [lr * math.exp(-z * se_ln), lr * math.exp(z * se_ln)]}
        if sen < 1 and spe > 0:
            lr = (1 - sen) / spe
            se_ln = math.sqrt(sen / ((1 - sen) * (a + c)) + (1 - spe) / (spe * (b + d)))
            out["lr_negative"] = {"estimate": lr, "ci": [lr * math.exp(-z * se_ln), lr * math.exp(z * se_ln)]}
        if 0 in (tp, fp, fn, tn):
            out["notes"].append("A zero cell: likelihood ratios use 0.5 added to every cell.")
    out["notes"].append("Predictive values here describe this sample's prevalence. In a population "
                        "with different prevalence they change; use the prevalence calculator below.")
    return out


def predictive_values(sensitivity: float, specificity: float, prevalence: float) -> dict:
    """Predictive values at a stated prevalence (Bayes' rule)."""
    for name, v in (("Sensitivity", sensitivity), ("Specificity", specificity), ("Prevalence", prevalence)):
        if not 0 <= v <= 1:
            raise ValueError(f"{name} must be between 0 and 1.")
    tp, fp = sensitivity * prevalence, (1 - specificity) * (1 - prevalence)
    fn, tn = (1 - sensitivity) * prevalence, specificity * (1 - prevalence)
    ppv = tp / (tp + fp) if tp + fp else None
    npv = tn / (tn + fn) if tn + fn else None
    per = 10_000
    return {"ppv": ppv, "npv": npv, "prevalence": prevalence,
            "per_10000": {"true_positive": tp * per, "false_positive": fp * per,
                          "false_negative": fn * per, "true_negative": tn * per},
            "curve": [{"prevalence": p / 200, **_pv(sensitivity, specificity, p / 200)}
                      for p in range(1, 200)]}


def _pv(se, sp, p):
    tp, fp, fn, tn = se * p, (1 - sp) * (1 - p), (1 - se) * p, sp * (1 - p)
    return {"ppv": tp / (tp + fp) if tp + fp else None, "npv": tn / (tn + fn) if tn + fn else None}


def rogan_gladen(apparent: float, sensitivity: float, specificity: float, n: int | None = None,
                 level: float = 0.95) -> dict:
    """True prevalence from the proportion testing positive, given the test's error rates."""
    for name, v in (("Apparent prevalence", apparent), ("Sensitivity", sensitivity), ("Specificity", specificity)):
        if not 0 <= v <= 1:
            raise ValueError(f"{name} must be between 0 and 1.")
    j = sensitivity + specificity - 1
    if j <= 0:
        raise ValueError("Sensitivity + specificity must exceed 1, or the test is no better than chance.")
    raw = (apparent + specificity - 1) / j
    out = {"apparent": apparent, "true_prevalence": min(1.0, max(0.0, raw)), "unclipped": raw}
    if raw < 0 or raw > 1:
        out["note"] = ("The corrected value fell outside 0 to 1 and was clipped. The test's error rates "
                       "are probably worse than assumed, or the sample is too small.")
    if n:
        z = stats.norm.ppf(0.5 + level / 2)
        se = math.sqrt(apparent * (1 - apparent) / n) / j
        out["ci"] = [max(0.0, raw - z * se), min(1.0, raw + z * se)]
        out["ci_note"] = "Assumes sensitivity and specificity are known exactly."
    return out
