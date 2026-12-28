"""Endpoints for the epidemiologist's tools. Each takes plain numbers or a line list and returns
the estimates with their intervals; nothing here is stored."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from ..epi import growth, linelist, samplesize, screening, standardize, surveillance, tables
from ..experiments.run import to_json

router = APIRouter(prefix="/api/epi")


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


Count = Field(ge=0, le=10**9)
Level = Field(0.95, gt=0.5, lt=1)


# ---------------------------------------------------------------- line lists ----------------

@router.get("/linelists")
def linelists():
    return to_json(linelist.builtin_index())


@router.get("/linelists/{key}")
def one_linelist(key: str):
    df, meta = linelist.builtin(key)
    prof = linelist.profile(df)
    return to_json({"meta": meta, "columns": list(df.columns), "rows": df.values.tolist(),
                    "profile": prof,
                    "config": {k: meta.get(k) for k in ("case", "positive", "onset", "age", "sex",
                                                         "design", "exposures", "exposure_time")}})


class ParseBody(Body):
    text: str = Field(min_length=1, max_length=20_000_000)


@router.post("/linelist/parse")
def parse(b: ParseBody):
    df = linelist.read_csv(b.text)
    prof = linelist.profile(df)
    return to_json({"columns": list(df.columns), "rows": df.head(500).values.tolist(),
                    "n": len(df), "profile": prof, "config": linelist.suggest(prof)})


class InvestigateBody(Body):
    source: str | None = Field(None, description="Key of a bundled line list.")
    text: str | None = Field(None, max_length=20_000_000)
    case: str | None = None
    positive: str | None = None
    onset: str | None = None
    age: str | None = None
    sex: str | None = None
    exposures: list[str] = Field([], max_length=200)
    exposure_time: str | None = None
    exposure_positive: str | None = None
    curve_by: str | None = None
    curve_unit: Literal["auto", "hour", "day", "week"] = "auto"
    design: Literal["cohort", "case_control"] = "cohort"
    age_breaks: list[float] = Field([0, 5, 18, 40, 65], min_length=2, max_length=15)
    level: float = Level


def _frame(source, text):
    if source:
        return linelist.builtin(source)[0]
    if text:
        return linelist.read_csv(text)
    raise ValueError("Choose a bundled line list or paste your own.")


@router.post("/investigate")
def investigate(b: InvestigateBody):
    df = _frame(b.source, b.text)
    cfg = b.model_dump(exclude={"source", "text"})
    return to_json(linelist.analyse(df, cfg))


class StratifyBody(Body):
    source: str | None = None
    text: str | None = Field(None, max_length=20_000_000)
    case: str
    positive: str | None = None
    exposure: str
    stratum: str
    level: float = Level


@router.post("/stratify")
def stratify(b: StratifyBody):
    df = _frame(b.source, b.text)
    return to_json(linelist.stratified(df, b.case, b.exposure, b.stratum, b.positive, b.level))


# ---------------------------------------------------------------- 2x2 tables ----------------

class TwoByTwo(Body):
    a: int = Count
    b: int = Count
    c: int = Count
    d: int = Count
    design: Literal["cohort", "case_control"] = "cohort"
    level: float = Level


@router.post("/table")
def table(b: TwoByTwo):
    return to_json(tables.two_by_two(b.a, b.b, b.c, b.d, b.design, b.level))


@router.post("/vaccine-effectiveness")
def ve(b: TwoByTwo):
    return to_json(tables.vaccine_effectiveness(b.a, b.b, b.c, b.d, b.design, b.level))


class MHBody(Body):
    tables: list[list[int]] = Field(min_length=2, max_length=50)
    level: float = Level


@router.post("/mantel-haenszel")
def mh(b: MHBody):
    for t in b.tables:
        if len(t) != 4 or any(x < 0 or x > 10**9 for x in t):
            raise ValueError("Each stratum needs four counts, a, b, c and d, all 0 or more.")
    return to_json(tables.mantel_haenszel(b.tables, b.level))


# ---------------------------------------------------------------- growth and delays ----------

class GrowthBody(Body):
    counts: list[float] = Field(min_length=4, max_length=3650)
    start: int = Field(0, ge=0)
    end: int | None = Field(None, ge=1)
    level: float = Level
    gi_mean: float | None = Field(None, gt=0, le=100)
    gi_sd: float | None = Field(None, gt=0, le=100)
    latent: float | None = Field(None, gt=0, le=100)
    infectious: float | None = Field(None, gt=0, le=100)
    method: Literal["quasi", "negbin"] = "quasi"


@router.post("/growth")
def growth_rate(b: GrowthBody):
    g = growth.fit_growth(b.counts, b.start, b.end, b.level, b.method)
    if b.gi_mean and b.gi_sd:
        g["reproduction"] = growth.reproduction_from_growth(g, b.gi_mean, b.gi_sd, b.latent, b.infectious)
    return to_json(g)


class DelayBody(Body):
    delays: list[float] = Field(min_length=5, max_length=100_000)
    family: Literal["lognormal", "gamma", "weibull", "all"] = "all"
    width: float = Field(1.0, ge=0, le=30)
    bootstrap: int = Field(200, ge=0, le=1000)
    seed: int = Field(1, ge=0, lt=2**32)


@router.post("/delay")
def delay(b: DelayBody):
    return to_json(growth.fit_delay(b.delays, b.family, b.width, b.bootstrap, b.seed))


@router.post("/serial-interval")
def serial(b: DelayBody):
    return to_json(growth.fit_serial_interval(b.delays, b.width, b.bootstrap, b.seed))


class NowcastBody(Body):
    counts: list[float] = Field(min_length=3, max_length=365)
    family: Literal["lognormal", "gamma", "weibull"] = "lognormal"
    p1: float
    p2: float = Field(gt=0)


@router.post("/nowcast")
def nowcast(b: NowcastBody):
    return to_json(growth.nowcast_from_delay(b.counts, b.family, b.p1, b.p2))


# ---------------------------------------------------------------- surveillance --------------

class DetectBody(Body):
    counts: list[float] = Field(min_length=10, max_length=20_000)
    method: Literal["ears_c1", "ears_c2", "ears_c3", "cusum", "farrington",
                    "farrington_1996"] = "ears_c2"
    period: int = Field(52, ge=2, le=366)
    alpha: float = Field(0.01, gt=0, lt=0.5)
    threshold: float | None = Field(None, gt=0, le=20)


@router.post("/surveillance/detect")
def detect(b: DetectBody):
    kw: dict = {}
    if b.method == "farrington":
        kw = {"period": b.period, "alpha": b.alpha}
    elif b.method == "farrington_1996":
        # alpha is one-sided here, as for the other methods; the published method is two-sided.
        kw = {"period": b.period, "alpha": 2 * b.alpha}
    elif b.threshold is not None and b.method.startswith("ears"):
        kw = {"threshold": b.threshold}
    return to_json(surveillance.detect(b.counts, b.method, **kw))


class EvaluateBody(Body):
    methods: list[Literal["ears_c1", "ears_c2", "ears_c3", "cusum", "farrington",
                          "farrington_1996"]] = Field(
        ["ears_c1", "ears_c2", "ears_c3", "cusum"], min_length=1, max_length=5)
    base: float = Field(20, gt=0, le=10_000)
    season_amp: float = Field(0.3, ge=0, le=0.95)
    period: int = Field(52, ge=4, le=366)
    n: int = Field(156, ge=40, le=1000)
    outbreak_size: float = Field(60, gt=0, le=1_000_000)
    outbreak_length: int = Field(6, ge=1, le=52)
    dispersion: float = Field(0.1, ge=0, le=5)
    trials: int = Field(200, ge=10, le=1000)
    seed: int = Field(1, ge=0, lt=2**32)


@router.post("/surveillance/evaluate")
def evaluate(b: EvaluateBody):
    d = b.model_dump(exclude={"methods"})
    if "farrington" in b.methods:
        d["trials"] = min(d["trials"], 100)
        d["n"] = max(d["n"], 2 * d["period"] + 20)
    if "farrington_1996" in b.methods:
        d["trials"] = min(d["trials"], 100)
        d["n"] = max(d["n"], 5 * d["period"] + 20)
    return to_json([surveillance.evaluate(m, **d) for m in b.methods])


# ---------------------------------------------------------------- standardisation -----------

class StdBody(Body):
    events: list[float] = Field(min_length=2, max_length=40)
    population: list[float] = Field(min_length=2, max_length=40)
    standard: Literal["segi", "custom"] = "segi"
    weights: list[float] | None = None
    level: float = Level
    per: float = Field(100_000, gt=0, le=1e9)


def _weights(b):
    if b.standard == "custom":
        if not b.weights:
            raise ValueError("Enter the standard population weights, one per age group.")
        return b.weights
    if len(b.events) != len(standardize.SEGI):
        raise ValueError(f"The Segi standard has {len(standardize.SEGI)} age groups "
                         "(0-4, 5-9, ... 75-79, 80+). Use that grouping or enter your own weights.")
    return standardize.SEGI


@router.get("/standards")
def standards():
    return {"segi": {"name": "Segi 1960 world standard", "labels": standardize.SEGI_LABELS,
                     "weights": standardize.SEGI}}


@router.post("/standardize/direct")
def std_direct(b: StdBody):
    return to_json(standardize.direct(b.events, b.population, _weights(b), b.level, b.per))


class StdCompare(StdBody):
    events_b: list[float] = Field(min_length=2, max_length=40)
    population_b: list[float] = Field(min_length=2, max_length=40)


@router.post("/standardize/compare")
def std_compare(b: StdCompare):
    return to_json(standardize.compare_direct(b.events, b.population, b.events_b, b.population_b,
                                              _weights(b), b.level, b.per))


class StdIndirect(Body):
    events: list[float] = Field(min_length=2, max_length=40)
    population: list[float] = Field(min_length=2, max_length=40)
    reference_rates: list[float] = Field(min_length=2, max_length=40)
    level: float = Level


@router.post("/standardize/indirect")
def std_indirect(b: StdIndirect):
    return to_json(standardize.indirect(b.events, b.population, b.reference_rates, b.level))


# ---------------------------------------------------------------- screening -----------------

class ScreenBody(Body):
    tp: int = Count
    fp: int = Count
    fn: int = Count
    tn: int = Count
    level: float = Level


@router.post("/screening/evaluate")
def screen(b: ScreenBody):
    return to_json(screening.evaluate(b.tp, b.fp, b.fn, b.tn, b.level))


class PVBody(Body):
    sensitivity: float = Field(ge=0, le=1)
    specificity: float = Field(ge=0, le=1)
    prevalence: float = Field(ge=0, le=1)


@router.post("/screening/predictive")
def pv(b: PVBody):
    return to_json(screening.predictive_values(b.sensitivity, b.specificity, b.prevalence))


class RGBody(Body):
    apparent: float = Field(ge=0, le=1)
    sensitivity: float = Field(ge=0, le=1)
    specificity: float = Field(ge=0, le=1)
    n: int | None = Field(None, ge=1, le=10**9)
    level: float = Level


@router.post("/screening/rogan-gladen")
def rg(b: RGBody):
    return to_json(screening.rogan_gladen(b.apparent, b.sensitivity, b.specificity, b.n, b.level))


# ---------------------------------------------------------------- sample size ---------------

class SampleBody(Body):
    kind: Literal["survey", "two_proportions", "cohort", "case_control", "power", "herd_immunity"]
    p: float | None = Field(None, gt=0, lt=1)
    margin: float = Field(0.05, gt=0, lt=1)
    population: float | None = Field(None, gt=1, le=1e10)
    design_effect: float = Field(1.0, ge=1, le=20)
    p1: float | None = Field(None, gt=0, lt=1)
    p2: float | None = Field(None, gt=0, lt=1)
    risk_ratio: float | None = Field(None, gt=0, le=100)
    odds_ratio: float | None = Field(None, gt=0, le=1000)
    power: float = Field(0.8, gt=0.1, lt=0.999)
    alpha: float = Field(0.05, gt=0, lt=0.5)
    ratio: float = Field(1.0, gt=0, le=20)
    n_per_group: int | None = Field(None, ge=2, le=10**9)
    r0: float | None = Field(None, gt=0, le=50)
    efficacy: float = Field(1.0, gt=0, le=1)
    level: float = Level


def _need(**kw):
    for name, v in kw.items():
        if v is None:
            raise ValueError(f"This calculator needs '{name}'.")


@router.post("/samplesize")
def sample(b: SampleBody):
    if b.kind == "survey":
        return samplesize.survey_proportion(b.p if b.p is not None else 0.5, b.margin, b.level,
                                            b.population, b.design_effect)
    if b.kind == "two_proportions":
        _need(p1=b.p1, p2=b.p2)
        return samplesize.compare_proportions(b.p1, b.p2, b.power, b.alpha, b.ratio)
    if b.kind == "cohort":
        _need(p=b.p, risk_ratio=b.risk_ratio)
        return samplesize.cohort_risk_ratio(b.p, b.risk_ratio, b.power, b.alpha, b.ratio)
    if b.kind == "case_control":
        _need(p=b.p, odds_ratio=b.odds_ratio)
        return samplesize.case_control(b.p, b.odds_ratio, b.power, b.alpha, b.ratio)
    if b.kind == "power":
        _need(p1=b.p1, p2=b.p2, n_per_group=b.n_per_group)
        return samplesize.power_for_proportions(b.p1, b.p2, b.n_per_group, b.alpha)
    _need(r0=b.r0)
    return samplesize.herd_immunity(b.r0, b.efficacy)
