"""Line lists: one row per person, as an outbreak investigation collects them.

From a line list this produces what the first days of an investigation need: who was affected
(person), when (the epidemic curve) and what they had in common (exposure by exposure attack rates).
"""

from __future__ import annotations

import io
import json
import warnings
from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd

from .tables import two_by_two, wilson

FILES = Path(__file__).resolve().parents[1] / "data" / "files"
YES = {"y", "yes", "true", "t", "1", "case", "positive", "pos", "ill", "sick", "confirmed", "+"}
NO = {"n", "no", "false", "f", "0", "control", "negative", "neg", "well", "not ill", "healthy", "-"}
MAX_ROWS = 200_000


# ---------------------------------------------------------------- reading ----------------------

@cache
def builtin_index() -> list[dict]:
    return json.loads((FILES / "linelists.json").read_text(encoding="utf-8"))


def builtin(key: str) -> tuple[pd.DataFrame, dict]:
    for m in builtin_index():
        if m["key"] == key:
            return pd.read_csv(FILES / f"linelist_{key}.csv", dtype=str, keep_default_na=False), m
    raise ValueError(f"No bundled line list called '{key}'. Choose from "
                     f"{', '.join(m['key'] for m in builtin_index())}.")


def read_csv(text: str) -> pd.DataFrame:
    """Read a pasted or uploaded table, whatever separator the spreadsheet used."""
    text = text.lstrip("\ufeff")
    if not text.strip():
        raise ValueError("The file is empty.")
    header = text.split("\n", 1)[0]
    counts = {s: header.count(s) for s in (",", ";", "\t", "|")}
    sep = max(counts, key=counts.get) if max(counts.values()) else ","
    try:
        df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False,
                         skipinitialspace=True)
    except Exception as e:
        raise ValueError(f"The file could not be read as a table: {e}") from None
    df.columns = [str(c).strip() for c in df.columns]
    if len(df.columns) < 2:
        raise ValueError("Found one column. Check that the first row holds the column names and "
                         "that the values are separated by commas, semicolons or tabs.")
    if len(df) == 0:
        raise ValueError("The file has column names but no rows.")
    if len(df) > MAX_ROWS:
        raise ValueError(f"That is {len(df):,} rows; the limit is {MAX_ROWS:,}.")
    if df.columns.duplicated().any():
        dup = df.columns[df.columns.duplicated()].tolist()
        raise ValueError(f"Two columns are both called {dup[0]!r}. Rename one.")
    return df.replace(r"^\s*(NA|N/A|na|n/a|NaN|nan|NULL|null|\.|-|\?|unknown|Unknown)?\s*$", "", regex=True)


def _numbers(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(",", "", regex=False), errors="coerce")


def _dates(s: pd.Series) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(s.replace("", np.nan), errors="coerce", format="mixed")


def profile(df: pd.DataFrame) -> list[dict]:
    """What each column looks like, so the interface can suggest what it is for."""
    out = []
    for c in df.columns:
        s = df[c].astype(str).str.strip()
        filled = s[s != ""]
        n = len(filled)
        u = filled.str.lower().unique()
        kind = "text"
        if n == 0:
            kind = "empty"
        elif set(u) <= (YES | NO) and 1 <= len(u) <= 3 and len(u) >= 1 and not set(u) <= {"0", "1"} | {"2"} - {"0", "1"}:
            kind = "binary"
        elif _numbers(filled).notna().mean() > 0.95:
            kind = "number" if not (set(u) <= {"0", "1"}) else "binary"
        elif _dates(filled).notna().mean() > 0.9 and filled.str.contains(r"\d").mean() > 0.9:
            kind = "date"
        elif len(u) <= max(12, 0.2 * n):
            kind = "category"
        out.append({"name": c, "kind": kind, "filled": int(n), "missing": int(len(df) - n),
                    "distinct": int(len(u)), "examples": filled.unique()[:4].tolist()})
    return out


def suggest(prof: list[dict]) -> dict:
    """A first guess at the roles of the columns; the person always confirms it."""
    def find(words, kinds):
        for p in prof:
            name = p["name"].lower().replace("_", " ").replace(".", " ")
            if p["kind"] in kinds and any(w in name for w in words):
                return p["name"]
        return None
    case = find(["ill", "case", "status", "sick", "outcome", "disease", "infected"], {"binary"})
    onset = find(["onset", "symptom", "illness date", "date"], {"date"})
    age = find(["age"], {"number"})
    sex = find(["sex", "gender"], {"category", "binary"})
    used = {case, onset, age, sex}
    exposures = [p["name"] for p in prof if p["kind"] == "binary" and p["name"] not in used
                 and p["distinct"] >= 2]
    return {"case": case, "onset": onset, "age": age, "sex": sex, "exposures": exposures,
            "design": "cohort"}


def as_binary(s: pd.Series, positive: str | None = None, name: str = "") -> pd.Series:
    """True, False or missing for a Yes/No style column. ``positive`` names the value that means yes."""
    x = s.fillna("").astype(str).str.strip()
    out = pd.Series(np.nan, index=s.index, dtype="float")
    if positive not in (None, ""):
        known = x != ""
        out[known] = (x[known].str.lower() == str(positive).strip().lower()).astype(float)
        return out
    low = x.str.lower()
    out[low.isin(YES)] = 1.0
    out[low.isin(NO)] = 0.0
    bad = x[(x != "") & out.isna()].unique()
    if len(bad):
        raise ValueError(f"Column '{name}' has values I cannot read as yes or no: "
                         f"{', '.join(map(repr, bad[:5]))}. Say which value means yes.")
    return out


# ---------------------------------------------------------------- analysis ---------------------

def _unit(span: pd.Timedelta, requested: str) -> tuple[str, pd.Timedelta]:
    if requested in ("hour", "day", "week"):
        unit = requested
    elif span <= pd.Timedelta(days=3):
        unit = "hour"
    elif span <= pd.Timedelta(days=100):
        unit = "day"
    else:
        unit = "week"
    return unit, {"hour": pd.Timedelta(hours=1), "day": pd.Timedelta(days=1),
                  "week": pd.Timedelta(days=7)}[unit]


def epidemic_curve(onset: pd.Series, by: pd.Series | None = None, unit: str = "auto") -> dict:
    t = onset.dropna()
    if t.empty:
        raise ValueError("No case has a usable onset date, so there is no epidemic curve.")
    if (t.max() - t.min()) / pd.Timedelta(days=1) > 5000:
        raise ValueError("The onset dates span more than 5,000 days. Check for a mistyped year.")
    unit, step = _unit(t.max() - t.min(), unit)
    floor = {"hour": "h", "day": "D", "week": "W-MON"}[unit]
    if unit == "week":  # weeks begin on Monday
        start = (t.min() - pd.Timedelta(days=t.min().weekday())).normalize()
        index = pd.date_range(start, t.max(), freq="7D")
    else:
        index = pd.date_range(t.min().floor(floor), t.max().floor(floor), freq=step)
    edges = index.append(index[-1:] + step)

    def counts(series):
        return np.histogram(series.astype("int64"), bins=edges.astype("int64"))[0]

    labels = [d.isoformat(timespec="minutes" if unit == "hour" else "seconds")[:16 if unit == "hour" else 10]
              for d in index]
    out = {"unit": unit, "bins": labels, "total": counts(t).tolist()}
    if by is not None:
        groups = by.loc[t.index].astype(str).replace("", "Unknown")
        levels = [g for g in groups.value_counts().index][:8]
        out["by"] = {g: counts(t[groups == g]).tolist() for g in levels}
    c = np.array(out["total"])
    out["peak"] = labels[int(c.argmax())]
    out["first"] = t.min().isoformat(timespec="minutes")
    out["last"] = t.max().isoformat(timespec="minutes")
    out["median"] = t.sort_values().iloc[len(t) // 2].isoformat(timespec="minutes")
    out["span_days"] = float((t.max() - t.min()) / pd.Timedelta(days=1))
    return out


def _lo(label: str) -> float:
    digits = "".join(ch if ch.isdigit() else " " for ch in str(label)).split()
    return float(digits[0]) if digits else -1.0


def age_groups(age: pd.Series, breaks=(0, 5, 18, 40, 65)) -> pd.Series:
    b = sorted(set(float(x) for x in breaks))
    labels = [f"{int(lo)}–{int(hi) - 1}" for lo, hi in zip(b, b[1:], strict=False)] + [f"{int(b[-1])}+"]
    cut = pd.cut(age, bins=b + [np.inf], right=False, labels=labels)
    return cut.astype(object).where(age.notna(), "")


def _by_level(case: pd.Series, groups: pd.Series, level: float, order=None) -> list[dict]:
    rows = []
    present = list(groups[groups != ""].unique())
    levels = [g for g in order if g in present] if order else sorted(present)
    for g in levels:
        m = groups == g
        k = int(case[m].sum())
        n = int(case[m].notna().sum())
        rows.append({"level": g, "n": int(m.sum()), "cases": k,
                     "attack_rate": (k / n) if n else None, "ci": wilson(k, n, level)})
    return rows


def exposure_table(case: pd.Series, exposures: dict[str, pd.Series], design: str,
                   level: float) -> list[dict]:
    rows = []
    for name, x in exposures.items():
        ok = case.notna() & x.notna()
        c, e = case[ok].astype(bool), x[ok].astype(bool)
        a, b = int((e & c).sum()), int((e & ~c).sum())
        cc, d = int((~e & c).sum()), int((~e & ~c).sum())
        if (a + b == 0) or (cc + d == 0) or (a + cc == 0) or (b + d == 0):
            rows.append({"exposure": name, "cells": {"a": a, "b": b, "c": cc, "d": d},
                         "missing": int(len(case) - ok.sum()), "note": "No contrast: everyone, or "
                         "no one, is exposed or ill, so nothing can be compared."})
            continue
        t = two_by_two(a, b, cc, d, design, level)
        cases_n, well_n = a + cc, b + d
        row = {"exposure": name, "cells": t["cells"], "missing": int(len(case) - ok.sum()),
               "percent_cases_exposed": a / cases_n, "percent_well_exposed": b / well_n,
               "odds_ratio": t["odds_ratio"], "odds_ratio_exact": t["odds_ratio_exact"],
               "p": t["tests"]["fisher_exact_p"], "p_chi_square": t["tests"]["chi_square"]["p"],
               "small_cells": t["tests"]["smallest_expected"] < 5}
        if design == "cohort":
            row.update({"attack_rate_exposed": t["risk"]["exposed"],
                        "attack_rate_unexposed": t["risk"]["unexposed"],
                        "risk_ratio": t.get("risk_ratio"), "risk_difference": t.get("risk_difference")})
        rows.append(row)
    rows.sort(key=lambda r: (r.get("p") is None, r.get("p") if r.get("p") is not None else 1))
    return rows


def incubation(exposure: pd.Series, onset: pd.Series) -> dict | None:
    ok = exposure.notna() & onset.notna()
    if ok.sum() < 3:
        return None
    hours = ((onset[ok] - exposure[ok]) / pd.Timedelta(hours=1)).to_numpy()
    if (hours < 0).any():
        hours = hours[hours >= 0]
        if len(hours) < 3:
            return None
    q = np.quantile(hours, [0, 0.25, 0.5, 0.75, 1])
    return {"n": int(len(hours)), "unit": "hours", "min": q[0], "q25": q[1], "median": q[2],
            "q75": q[3], "max": q[4], "mean": float(hours.mean())}


def analyse(df: pd.DataFrame, cfg: dict) -> dict:
    """Describe a line list and screen its exposures. ``cfg`` names the columns."""
    level = float(cfg.get("level", 0.95))
    design = cfg.get("design", "cohort")
    cols = set(df.columns)

    def col(key):
        c = cfg.get(key)
        if c in (None, ""):
            return None
        if c not in cols:
            raise ValueError(f"There is no column called '{c}'.")
        return c

    notes: list[str] = []
    case_col, onset_col, age_col, sex_col = col("case"), col("onset"), col("age"), col("sex")
    case = as_binary(df[case_col], cfg.get("positive"), case_col) if case_col else None
    onset = _dates(df[onset_col]) if onset_col else None
    if onset is not None and onset.notna().sum() == 0 and df[onset_col].astype(str).str.strip().ne("").any():
        raise ValueError(f"None of the values in '{onset_col}' could be read as dates. Use a "
                         "format like 2024-03-17 or 2024-03-17 14:30.")
    if case is not None and onset is not None:
        stray = int((case.eq(0) & onset.notna()).sum())
        if stray:
            notes.append(f"{stray} people marked as not ill have an onset date. Check the case column.")
        use = onset.where(case.ne(0))
    else:
        use = onset

    n = len(df)
    out: dict = {"rows": n, "design": design, "level": level, "notes": notes,
                 "columns": {"case": case_col, "onset": onset_col, "age": age_col, "sex": sex_col}}
    if case is not None:
        k = int(case.sum())
        known = int(case.notna().sum())
        out["summary"] = {"people": n, "with_status": known, "cases": k, "non_cases": known - k,
                          "attack_rate": (k / known) if known and design == "cohort" else None,
                          "attack_rate_ci": wilson(k, known, level) if design == "cohort" else None}
        if known < n:
            notes.append(f"{n - known} rows have no case status and are left out of the tables.")
        if design == "case_control":
            notes.append("Case-control design: the share of people who are cases was chosen by the "
                         "investigators, so no attack rates are shown.")
    else:
        out["summary"] = {"people": n, "cases": n, "attack_rate": None}
    base = case if case is not None else pd.Series(1.0, index=df.index)

    if use is not None:
        by = df[col("curve_by")] if col("curve_by") else None
        out["curve"] = epidemic_curve(use, by, cfg.get("curve_unit", "auto"))
        missing = int((base.eq(1) & onset.isna()).sum())
        if missing:
            notes.append(f"{missing} cases have no onset date and are not on the curve.")

    person: dict = {}
    if age_col:
        age = _numbers(df[age_col])
        if (age.dropna() < 0).any() or (age.dropna() > 120).any():
            notes.append(f"Some ages in '{age_col}' are below 0 or above 120. Check them.")
        cases_age = age[base.eq(1)].dropna()
        if len(cases_age):
            q = np.quantile(cases_age, [0, 0.25, 0.5, 0.75, 1])
            person["age_of_cases"] = {"n": int(len(cases_age)), "min": q[0], "q25": q[1],
                                      "median": q[2], "q75": q[3], "max": q[4]}
        groups = age_groups(age, cfg.get("age_breaks", (0, 5, 18, 40, 65)))
        if case is not None:
            person["by_age"] = _by_level(case, groups, level, list(groups.cat.categories)
                                         if hasattr(groups, "cat") else sorted(
                                             groups.unique(), key=lambda g: (g == "", _lo(g))))
    if sex_col and case is not None:
        person["by_sex"] = _by_level(case, df[sex_col].astype(str).str.strip(), level)
    out["person"] = person

    if case is not None and cfg.get("exposures"):
        ex = {c: as_binary(df[c], cfg.get("exposure_positive"), c) for c in cfg["exposures"]
              if c in cols and c != case_col}
        out["exposures"] = exposure_table(case, ex, design, level)
        out["screening_note"] = (
            f"{len(ex)} exposures were each compared with illness, so about {0.05 * len(ex):.1f} "
            "would reach p < 0.05 by chance alone. Look for the exposure that explains most cases, "
            "not only the smallest p-value.")
        out["suspect"] = _suspect(out["exposures"], design)
    if cfg.get("exposure_time") and onset is not None:
        et = _dates(df[col("exposure_time")])
        out["incubation"] = incubation(et.where(base.eq(1)), onset)
    return out


def _suspect(rows: list[dict], design: str) -> dict | None:
    """The exposure that best explains the cases: most ill people exposed, and a clear contrast."""
    scored = [r for r in rows if "odds_ratio" in r and r["p"] is not None and r["p"] < 0.05
              and (r["odds_ratio"]["estimate"] > 1)]
    if not scored:
        return None
    best = max(scored, key=lambda r: (r["percent_cases_exposed"] - r["percent_well_exposed"]))
    return {"exposure": best["exposure"], "percent_cases_exposed": best["percent_cases_exposed"],
            "percent_well_exposed": best["percent_well_exposed"],
            "reason": "the largest gap between the share of ill and of well people who were exposed"}


def stratified(df: pd.DataFrame, case_col: str, exposure_col: str, stratum_col: str,
               positive: str | None = None, level: float = 0.95) -> dict:
    """Mantel-Haenszel across the levels of a second variable, to separate two exposures that
    travel together (everyone who ate the ice cream also ate the cake) from each other."""
    from .tables import mantel_haenszel
    for c in (case_col, exposure_col, stratum_col):
        if c not in df.columns:
            raise ValueError(f"There is no column called '{c}'.")
    case = as_binary(df[case_col], positive, case_col)
    exp = as_binary(df[exposure_col], None, exposure_col)
    st = df[stratum_col].astype(str).str.strip()
    tables, labels = [], []
    for g in st[st != ""].unique():
        m = (st == g) & case.notna() & exp.notna()
        c, e = case[m].astype(bool), exp[m].astype(bool)
        t = [int((e & c).sum()), int((e & ~c).sum()), int((~e & c).sum()), int((~e & ~c).sum())]
        if sum(t) > 0:
            tables.append(t)
            labels.append(g)
    if len(tables) < 2:
        raise ValueError(f"'{stratum_col}' needs at least two levels with data.")
    if len(tables) > 20:
        raise ValueError(f"'{stratum_col}' has {len(tables)} levels. Use a variable with fewer.")
    res = mantel_haenszel(tables, level)
    for s, g in zip(res["strata"], labels, strict=True):
        s["level"] = g
    return res
