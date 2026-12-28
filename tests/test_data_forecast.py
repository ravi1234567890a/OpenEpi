import numpy as np
import pytest

from epiloom.data import clean, covid_places, get_dataset, list_datasets, parse_csv, validate
from epiloom.forecast import METHODS, evaluate_rolling, forecast, summarise

DATES = [f"2024-01-{d:02d}" for d in range(1, 15)]


def messages(*a, **k):
    return " ".join(i.message for i in validate(*a, **k))


def test_bundled_data_pass_their_own_checks():
    for d in list_datasets():
        assert not [i for i in validate(d.dates, d.counts, d.population, d.kind) if i.level == "error"]
        assert d.citation and d.source["sha256"] and d.source["license"]


def test_known_totals():
    # Figures stated in the data's own documentation.
    assert sum(get_dataset("zika_yap_2007").counts) == 108
    assert sum(get_dataset("measles_hagelloch_1861").counts) == 188
    assert max(get_dataset("flu_school_1978").counts) == 298
    assert len(covid_places()["places"]) > 180


def test_checks_catch_problems():
    y = list(range(1, 15))
    assert "never fall" in messages(DATES, y)
    assert "negative" in messages(DATES, [-1, *y[1:]])
    assert "more than once" in messages([DATES[0], *DATES[:-1]], y)
    assert "unevenly" in messages([*DATES[:-1], "2024-02-20"], y)
    assert "more than the population" in messages(DATES, y, 10)
    assert "whole numbers" in messages(DATES, [1.5, *y[1:]])


def test_cleaning_does_what_it_says_and_logs_it():
    d, c, log = clean([DATES[2], DATES[0], DATES[3]], [3, 1, -4], sort=True, fill_gaps=True,
                      negatives_to_missing=True)
    assert d == DATES[:4] and c[0] == 1 and np.isnan(c[1]) and c[2] == 3 and np.isnan(c[3])
    assert len(log) == 3
    d, c, log = clean([*DATES, "2024-01-15"], [1] * 15, weekly=True)
    assert c == [7, 7] and "1 leftover" in log[0]


def test_csv_errors_name_the_row():
    assert parse_csv("date,cases\n2024-01-01,3\n2024-01-02,\n")[1][0] == 3
    with pytest.raises(ValueError, match="Row 3"):
        parse_csv("date,cases\n2024-01-01,3\n2024-01-02,x\n")
    with pytest.raises(ValueError, match="dates"):
        parse_csv("a,b\n1,2\n")


@pytest.mark.parametrize("method", METHODS)
def test_forecasts_are_valid_and_repeatable(method):
    y = np.array([20, 35, 60, 100, 160, 240, 330, 400, 430, 410.0])
    a = forecast(method, y, 4, seed=5, population=1e6)
    assert a.shape == (4, 23) and np.all(a >= 0) and np.all(np.diff(a, axis=1) >= 0)
    assert np.array_equal(a, forecast(method, y, 4, seed=5, population=1e6))


def test_evaluation_cannot_see_the_future():
    y = np.array(get_dataset("covid:Germany").counts)
    z = y.copy()
    z[60:] = 1.0
    a = evaluate_rolling(y, list(METHODS), [60], population=8e7)
    b = evaluate_rolling(z, list(METHODS), [60], population=8e7)
    assert [r["median"] for r in a] == [r["median"] for r in b]
    assert [r["observed"] for r in a] != [r["observed"] for r in b]


def test_sir_forecasts_its_own_epidemic_well():
    from epiloom.models import get_model, simulate
    m = get_model("sir")
    tr = simulate(m, {"beta": 0.32, "infectious_period": 5}, m.initial_state(1e6, 50),
                  np.arange(0, 7 * 27, 7))
    s = {r["method"]: r["relative_wis"] for r in summarise(
        evaluate_rolling(np.round(tr.incidence), ["persistence", "sir"], range(9, 20, 2),
                         population=1e6))}
    assert s["sir"] < 0.6


def test_neural_windows_stop_at_the_cutoff():
    from epiloom.forecast.neural import windows
    y = np.arange(1, 61, dtype=float)
    last = [np.exp(t[-1] + np.log1p(y[o - 1])) - 1
            for o, (_, t) in zip(range(10, 100), windows(y, 1e6, 4, 0, 40))]
    assert max(last) == pytest.approx(40)


def test_semicolon_and_tab_files_are_read():
    from epiloom.data import parse_csv
    base = "date;cases\n2024-01-01;3\n2024-01-02;5\n2024-01-03;9\n"
    for text in (base, base.replace(";", "\t"), "\ufeff" + base):
        dates, counts = parse_csv(text)
        assert dates[0] == "2024-01-01" and counts == [3.0, 5.0, 9.0]


def test_a_series_of_zeros_is_refused():
    from epiloom.data import validate
    issues = validate([f"2024-01-{d:02d}" for d in range(1, 11)], [0.0] * 10, 1000)
    assert any(i.level == "error" and "zero" in i.message for i in issues)


def test_bundled_files_match_their_recorded_checksums():
    import hashlib
    from pathlib import Path

    import epiloom.data
    files = Path(epiloom.data.__file__).parent / "files"
    sums = dict(reversed(line.split("  ")) for line in (files / "SHA256SUMS").read_text().splitlines())
    assert len(sums) == len(list(files.glob("*.csv"))) == 15
    for name, sha in sums.items():
        assert hashlib.sha256((files / name).read_bytes()).hexdigest() == sha, name
