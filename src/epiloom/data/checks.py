"""Reading, checking and cleaning case series.

Checks report problems; they never change data. ``clean`` makes only the changes it is asked for and
returns a log of them, so an analysis can always say what was done to its data.
"""

from __future__ import annotations

import io
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Issue:
    level: str  # "error" stops an analysis; "warning" needs a look
    message: str


def parse_csv(text: str, date_column: str | None = None, count_column: str | None = None):
    """Read a CSV with a date column and a count column. Returns (dates, counts)."""
    # Spreadsheets in many countries save with semicolons or tabs, so go by the header row.
    header = text.lstrip("\ufeff").split("\n", 1)[0]
    sep = max(",;\t|", key=header.count) if header.count(",") + header.count(";") + \
        header.count("\t") + header.count("|") else ","
    try:
        d = pd.read_csv(io.StringIO(text), sep=sep)
    except Exception as e:
        raise ValueError(f"Could not read this as a CSV file: {e}") from None
    if d.empty or d.shape[1] < 2:
        raise ValueError("The file needs a header row and at least two columns: a date and a count.")
    names = {str(c).strip().lower(): c for c in d.columns}

    def pick(asked, options, what):
        if asked:
            if asked not in d.columns:
                raise ValueError(f"There is no column named '{asked}'.")
            return asked
        found = [names[o] for o in options if o in names]
        if not found:
            raise ValueError(f"Could not tell which column holds the {what}. "
                             f"Name it one of: {', '.join(options)}.")
        return found[0]

    dc = pick(date_column, ["date", "day", "week", "week_ending", "onset_date"], "dates")
    cc = pick(count_column, ["count", "cases", "new_cases", "incidence", "value", "confirmed"],
              "counts")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # pandas notes that it guessed the format
        dates = pd.to_datetime(d[dc], errors="coerce")
    if dates.isna().any():
        row = int(np.flatnonzero(dates.isna())[0])
        raise ValueError(f"Row {row + 2} has a date that could not be read: '{d[dc].iloc[row]}'.")
    counts = pd.to_numeric(d[cc], errors="coerce")
    bad = counts.isna() & d[cc].notna()
    if bad.any():
        row = int(np.flatnonzero(bad)[0])
        raise ValueError(f"Row {row + 2} has a count that is not a number: '{d[cc].iloc[row]}'.")
    return list(dates.dt.strftime("%Y-%m-%d")), [float(c) for c in counts]


def validate(dates, counts, population: float | None = None, kind="incidence") -> list[Issue]:
    t, y = pd.DatetimeIndex(pd.to_datetime(list(dates))), np.asarray(counts, dtype=float)
    out = []

    def add(level, msg):
        out.append(Issue(level, msg))

    if len(y) < 5:
        add("error", f"Only {len(y)} observations; at least 5 are needed.")
        return out
    if t.has_duplicates:
        add("error", f"{int(t.duplicated().sum())} dates appear more than once.")
    if not t.is_monotonic_increasing:
        add("error", "Dates are not in order.")
    gaps = np.diff(t.values).astype("timedelta64[D]").astype(int)
    if not t.has_duplicates and t.is_monotonic_increasing and len(set(gaps)) > 1:
        usual = int(np.median(gaps))
        add("error", f"Dates are unevenly spaced: usually {usual} day(s) apart, but "
                     f"{int(np.sum(gaps != usual))} gap(s) differ.")
    if np.any(y < 0):
        add("error", f"{int(np.sum(y < 0))} counts are negative, often a sign of revised totals.")
    if np.isnan(y).any():
        add("warning", f"{int(np.isnan(y).sum())} counts are missing.")
    ok = y[~np.isnan(y)]
    if len(ok) and ok.max() == 0:
        add("error", "Every count is zero, so there is nothing to analyse.")
    if np.any(ok % 1):
        add("warning", "Some counts are not whole numbers, as smoothed data often are. "
                       "The fitting methods assume raw counts.")
    if len(ok) > 10 and np.all(np.diff(ok) >= 0) and ok[-1] > ok[0]:
        add("warning", "Counts never fall. This may be a cumulative total, not new cases.")
    if population:
        size = np.sum(ok) if kind == "incidence" else np.max(ok, initial=0)
        if size > population:
            add("error", f"The counts reach {size:,.0f}, more than the population of {population:,.0f}.")
    if len(ok) >= 28 and set(gaps) == {1}:
        by_day = pd.Series(y, index=t).groupby(t.dayofweek).mean()
        if by_day.min() < 0.5 * by_day.mean() and np.nansum(y) > 500:
            add("warning", "Counts dip on the same weekday each week, a reporting pattern. "
                           "Weekly totals would remove it.")
    return out


def clean(dates, counts, sort=False, fill_gaps=False, negatives_to_missing=False, weekly=False):
    """Apply the requested fixes. Returns (dates, counts, log of what changed)."""
    s = pd.Series(np.asarray(counts, dtype=float), index=pd.to_datetime(list(dates)))
    log = []
    if sort and not s.index.is_monotonic_increasing:
        s = s.sort_index()
        log.append("Sorted by date.")
    if s.index.has_duplicates:
        raise ValueError("Repeated dates cannot be fixed automatically. Decide which rows to keep.")
    if negatives_to_missing and (s < 0).any():
        log.append(f"Set {int((s < 0).sum())} negative count(s) to missing.")
        s = s.where(s >= 0)
    if fill_gaps and len(s) > 1:
        step = int(np.median(np.diff(s.index.values).astype("timedelta64[D]").astype(int)))
        full = pd.date_range(s.index[0], s.index[-1], freq=f"{step}D")
        if not s.index.isin(full).all():
            raise ValueError("Dates do not fall on a regular grid, so gaps cannot be filled.")
        if len(full) > len(s):
            log.append(f"Added {len(full) - len(s)} missing date(s) with no count.")
            s = s.reindex(full)
    if weekly:
        if len(s) < 2 or set(np.diff(s.index.values).astype("timedelta64[D]").astype(int)) != {1}:
            raise ValueError("Weekly totals need complete daily data.")
        n = len(s) // 7
        v = s.values[: n * 7].reshape(n, 7)
        log.append(f"Summed to {n} weeks" + (f", dropping {len(s) - n * 7} leftover day(s)."
                                             if len(s) % 7 else "."))
        # A week with any missing day stays missing instead of being undercounted.
        s = pd.Series(v.sum(axis=1), index=s.index[: n * 7 : 7])
    return list(s.index.strftime("%Y-%m-%d")), s.tolist(), log
