"""What an experiment is: a complete, validated description that determines its result."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Spec(BaseModel):
    # Unknown fields are refused, so a misspelt setting cannot be silently ignored. Infinity and
    # NaN are refused because they cannot be stored as JSON.
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Control(Spec):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    reduction: float = Field(ge=0, le=1)


class AgeSpec(Spec):
    """Split everyone into eight ten-year age bands that mix as the POLYMOD survey measured."""

    country: str = Field("USA", min_length=3, max_length=3)
    year: int = Field(2025, ge=2024, le=2080)
    survey: str = "All"
    #: How easily each band is infected, relative to the others (eight values).
    susceptibility: list[float] | None = Field(None, min_length=8, max_length=8)


class RegionSpec(Spec):
    name: str = Field(min_length=1, max_length=40)
    share: float = Field(gt=0)
    #: How strongly infections here follow the control measures: 1 fully, 0 not at all.
    response: float = Field(1, ge=0, le=1)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)


class StructureSpec(Spec):
    """Features added to the chosen model. Each one adds parameters; see /api/structure."""

    latent_stages: int = Field(1, ge=1, le=10)
    infectious_stages: int = Field(1, ge=1, le=10)
    waning: bool = False
    hospitals: bool = False
    vaccination: bool = False
    behaviour: bool = False
    seasonality: bool = False
    ages: AgeSpec | None = None
    regions: list[RegionSpec] = Field([], max_length=12)
    #: Share of people's time spent in other regions, split by population and distance.
    travel_share: float = Field(0.02, ge=0, le=1)
    #: Or the whole travel matrix: row a gives where region a's people spend their time.
    travel: list[list[float]] | None = None
    seed_region: int = Field(0, ge=0)

    @model_validator(mode="after")
    def _regions(self):
        if len(self.regions) == 1:
            raise ValueError("Give at least two regions, or none.")
        if self.regions and self.seed_region >= len(self.regions):
            raise ValueError("The first infection must start in one of the regions.")
        if self.travel is not None and len(self.travel) != len(self.regions):
            raise ValueError("The travel matrix needs one row per region.")
        located = [r.latitude is not None and r.longitude is not None for r in self.regions]
        if any(located) and not all(located):
            raise ValueError("Give a position for every region, or for none.")
        return self


class SimulateSpec(Spec):
    """Solve a model, optionally with random runs alongside."""

    model: str = "seir"
    structure: StructureSpec | None = None
    params: dict[str, float] = {}
    population: float = Field(100_000, ge=10, le=1e10)
    initial_infected: float = Field(10, gt=0)
    immune_fraction: float = Field(0, ge=0, le=1)
    days: int = Field(180, ge=2, le=3650)
    interventions: list[Control] = Field([], max_length=10)
    solver: Literal["dopri5", "rk4", "euler", "lsoda"] = "dopri5"
    step: float = Field(0.25, ge=0.01, le=5)
    stochastic_runs: int = Field(0, ge=0, le=500)
    seed: int = Field(1, ge=0, lt=2**32)

    @model_validator(mode="after")
    def _budget(self):
        if self.stochastic_runs * self.days > 100_000:
            raise ValueError("Too much random simulation: keep runs × days at or below 100,000.")
        return self


class FreeSpec(Spec):
    low: float = Field(ge=0)
    high: float = Field(gt=0)


class FitSpec(Spec):
    """Estimate parameters from data."""

    dataset: str = "flu_school_1978"
    model: str = "sir"
    free: dict[str, FreeSpec] = Field(min_length=1, max_length=7)
    fixed: dict[str, float] = {}
    #: Use only observations [start, end) of the series.
    start: int = Field(0, ge=0)
    end: int | None = Field(None, gt=0)
    likelihood: Literal["negbin", "poisson", "negbin_ar"] = "negbin"
    bayes: bool = True
    chains: int = Field(32, ge=8, le=64)
    iterations: int = Field(1500, ge=200, le=6000)
    seed: int = Field(1, ge=0, lt=2**32)

    @model_validator(mode="after")
    def _budget(self):
        # On a long series with a model that has a latent stage, the default already takes
        # minutes, so the sampler cannot be asked for more than twice that.
        if self.bayes and self.chains * self.iterations > 96_000:
            raise ValueError("The Bayesian sampler is asked for too much: keep chains x iterations "
                             "at or below 96,000, or turn the Bayesian fit off.")
        return self


class NetworkSpec(Spec):
    """Spread on a contact network, next to the well-mixed model with the same early growth."""

    network: Literal["random", "small_world", "scale_free"] = "scale_free"
    people: int = Field(2000, ge=50, le=10_000)
    mean_degree: float = Field(8, ge=2, le=40)
    rewiring: float = Field(0.1, ge=0, le=1)
    per_contact_rate: float = Field(0.06, ge=0, le=5)
    infectious_period: float = Field(5, ge=0.5, le=60)
    latent_period: float = Field(0, ge=0, le=60)
    initial: int = Field(5, ge=1)
    days: int = Field(120, ge=5, le=365)
    runs: int = Field(20, ge=1, le=100)
    immunise: float = Field(0, ge=0, le=0.95)
    target_hubs: bool = False
    seed: int = Field(1, ge=0, lt=2**32)

    @model_validator(mode="after")
    def _budget(self):
        if self.people * self.runs > 200_000:
            raise ValueError("Too large to run here: keep people × runs at or below 200,000.")
        return self


class ForecastSpec(Spec):
    """Forecast from many past dates and score against what happened next."""

    dataset: str = "covid:Germany"
    methods: list[Literal["persistence", "persistence_ratio", "trend", "sir", "seir"]] = Field(
        ["persistence", "trend", "sir", "seir"], min_length=1, max_length=5)
    first_origin: int = Field(30, ge=6)
    last_origin: int | None = None
    every: int = Field(4, ge=1, le=52)
    horizon: int = Field(4, ge=1, le=8)
    infectious_period: float = Field(5, ge=0.5, le=60)
    latent_period: float = Field(3, ge=0.2, le=60)
    seed: int = Field(1, ge=0, lt=2**32)

    @model_validator(mode="after")
    def _unique(self):
        if len(set(self.methods)) != len(self.methods):
            raise ValueError("List each method once.")
        return self


class RtSpec(Spec):
    """Reproduction number over time, from daily counts."""

    dataset: str = "sars_canada_2003"
    mean_serial_interval: float = Field(8.4, gt=0.5, le=60)
    sd_serial_interval: float = Field(3.8, gt=0.1, le=60)
    window: int = Field(7, ge=1, le=60)
    seed: int = 1


SPECS = {"simulate": SimulateSpec, "fit": FitSpec, "network": NetworkSpec,
         "forecast": ForecastSpec, "rt": RtSpec}


class PolicySpec(Spec):
    start: float = Field(0, ge=0)
    end: float = Field(gt=0)
    closures: list[Literal["classroom", "workplace", "neighbourhood", "household"]] = []
    reductions: dict[str, float] = {}
    isolation: float = Field(0, ge=0, le=1)
    isolation_delay: float = Field(1, ge=0, le=30)
    #: Cities (by position in the list of cities) where the measure applies. Empty: everywhere.
    cities: list[int] = Field([], max_length=50)


class CitySpec(Spec):
    name: str = Field(min_length=1, max_length=40)
    share: float = Field(gt=0)


class VaccinationSpec(Spec):
    start: float = Field(0, ge=0)
    doses_per_day: float = Field(0, ge=0, le=0.2)
    efficacy: float = Field(0.9, ge=0, le=1)
    oldest_first: bool = True
    minimum_age: int = Field(0, ge=0, le=100)


class PopulationSpec(Spec):
    """Follow every person in a town, city or small country, one by one."""

    disease: str = "covid_ancestral"
    #: Anything set here replaces the catalogue value.
    overrides: dict[str, float | None] = {}
    country: str = "USA"
    year: int = Field(2025, ge=2024, le=2080)
    people: int = Field(100_000, ge=1000, le=5_000_000)
    household_size: float | None = Field(None, gt=1, le=12)
    class_size: int = Field(25, ge=2, le=200)
    workplace_size: int = Field(20, ge=2, le=1000)
    neighbourhood_size: int = Field(500, ge=10, le=5000)
    employment: float = Field(0.72, ge=0, le=1)
    initial_infections: int = Field(50, ge=1, le=100_000)
    imported_per_day: float = Field(0, ge=0, le=1000)
    days: int = Field(240, ge=10, le=1095)
    seasonality: float = Field(0, ge=0, le=0.9)
    policies: list[PolicySpec] = Field([], max_length=8)
    vaccination: VaccinationSpec | None = None
    #: Transmission split between home, school, work and neighbourhood.
    weights: dict[str, float] = {}
    #: Towns or cities, each with its share of the people. Empty: one place.
    cities: list[CitySpec] = Field([], max_length=50)
    #: Share of pupils and working-age people who study or work in another city.
    commuting: float = Field(0.05, ge=0, le=1)
    #: City the first infections are in; None spreads them over everyone.
    seed_city: int | None = Field(None, ge=0)
    #: Share of people ill at which contacts outside the home fall by half; None turns it off.
    behaviour_threshold: float | None = Field(None, gt=0, le=0.5)
    behaviour_steepness: float = Field(2, ge=0.5, le=10)
    runs: int = Field(3, ge=1, le=10)
    seed: int = Field(1, ge=0, lt=2**32)

    @model_validator(mode="after")
    def _budget(self):
        if self.people * self.days * self.runs > 3.0e9:
            raise ValueError("That is too much work for one run: people x days x runs must stay "
                             "under 3 billion. Use fewer people, fewer days or fewer runs.")
        if self.policies and any(p.end <= p.start for p in self.policies):
            raise ValueError("Each measure must end after it starts.")
        if self.weights and (sum(self.weights.values()) <= 0
                             or any(v < 0 for v in self.weights.values())):
            raise ValueError("Setting weights must be zero or more, and not all zero.")
        if len(self.cities) == 1:
            raise ValueError("Give at least two cities, or none.")
        known = range(max(len(self.cities), 1))
        if self.seed_city is not None and self.seed_city not in known:
            raise ValueError("The first infections must start in one of the cities.")
        if any(c not in known for p in self.policies for c in p.cities):
            raise ValueError("A measure names a city that is not in the list.")
        return self


class TriggerSpec(Spec):
    cases_per_100k: float = Field(50, ge=0.1, le=100_000)
    reduction: float = Field(0.4, ge=0, le=0.95)
    duration: int = Field(60, ge=1, le=1825)
    afterwards: float = Field(0, ge=0, le=0.95)


class RolloutSpec(Spec):
    start_day: int = Field(120, ge=0, le=3650)
    doses_per_day: float = Field(0.004, ge=0, le=0.05)
    efficacy: float = Field(0.8, ge=0, le=1)
    allocation: Literal["even", "rich_first", "none"] = "even"
    oldest_first: bool = True


class PandemicSpec(Spec):
    """Spread between countries, with real flight connections, starting on any date."""

    disease: str = "covid_ancestral"
    overrides: dict[str, float | None] = {}
    start: str = "2027-03-01"
    days: int = Field(540, ge=30, le=3650)
    seed_country: str = "CHN"
    seed_infections: int = Field(100, ge=1, le=1_000_000)
    travel_rate: float = Field(0.0015, ge=0, le=0.05)
    seasonality: float = Field(0.15, ge=0, le=0.9)
    reporting: float = Field(0.3, gt=0, le=1)
    trigger: TriggerSpec | None = TriggerSpec()
    rollout: RolloutSpec | None = None
    #: Leave empty for every country.
    only: list[str] = Field([], max_length=200)
    #: Countries to split into their largest cities and the rest of the country.
    split: list[str] = Field([], max_length=20)
    cities_per_country: int = Field(5, ge=1, le=10)
    #: Share of people travelling within a split country each day.
    domestic_travel: float = Field(0.01, ge=0, le=0.2)
    seed: int = Field(1, ge=0, lt=2**32)

    @model_validator(mode="after")
    def _dates(self):
        from datetime import date
        try:
            date.fromisoformat(self.start)
        except ValueError:
            raise ValueError("The start date must be written as YYYY-MM-DD.") from None
        return self


SPECS["population"] = PopulationSpec
SPECS["pandemic"] = PandemicSpec


class MeasureSpec(Spec):
    """A period of reduced contact. Each number multiplies that setting's contacts (1 = unchanged)."""

    start: int = Field(0, ge=0, le=3650)
    end: int | None = Field(None, ge=1, le=3650)
    household: float = Field(1, ge=0, le=1.5)
    classroom: float = Field(1, ge=0, le=1)
    workplace: float = Field(1, ge=0, le=1)
    neighbourhood: float = Field(1, ge=0, le=1)
    other: float = Field(1, ge=0, le=1)

    @model_validator(mode="after")
    def _order(self):
        if self.end is not None and self.end <= self.start:
            raise ValueError("A measure must end after it starts.")
        return self


class ScenarioVaccinationSpec(Spec):
    start: int = Field(0, ge=0, le=3650)
    #: Share of the whole population offered a dose each day.
    doses_per_day: float = Field(0.002, gt=0, le=0.05)
    efficacy: float = Field(0.8, ge=0, le=1)
    order: Literal["oldest_first", "youngest_first", "adults_first", "everyone"] = "oldest_first"
    uptake: float = Field(0.8, gt=0, le=1)


class ScenarioItem(Spec):
    name: str = Field(min_length=1, max_length=80)
    measures: list[MeasureSpec] = Field([], max_length=12)
    vaccination: ScenarioVaccinationSpec | None = None


class HospitalSpec(Spec):
    fraction: float = Field(0.04, ge=0, le=1)
    delay: int = Field(7, ge=0, le=60)
    stay: int = Field(7, ge=1, le=90)
    beds_per_100k: float | None = Field(None, gt=0, le=5000)


class ScenarioSpec(Spec):
    """Compare ways of responding to an outbreak, with uncertain inputs drawn from their ranges."""

    disease: str = "covid_ancestral"
    #: Most likely values, replacing the catalogue's.
    overrides: dict[str, float | None] = {}
    #: A (low, high) range replacing the catalogue's, per quantity.
    ranges: dict[str, tuple[float, float]] = {}
    #: Quantities to draw from their ranges; the rest stay at their most likely value.
    vary: list[Literal["r0", "latent_period", "infectious_period", "asymptomatic_fraction",
                       "immunity_years", "cfr"]] = ["r0", "latent_period", "infectious_period",
                                                     "asymptomatic_fraction", "immunity_years", "cfr"]
    country: str = "USA"
    start: str = "2027-01-15"
    days: int = Field(365, ge=30, le=1500)
    samples: int = Field(300, ge=1, le=2000)
    seed_infections: float = Field(50, gt=0, le=1e7)
    seasonality: float = Field(0.15, ge=0, le=0.9)
    relative_infectiousness: float = Field(0.5, ge=0, le=1)
    hospital: HospitalSpec = HospitalSpec()
    scenarios: list[ScenarioItem] = Field(min_length=1, max_length=8)
    sensitivity: bool = True
    seed: int = Field(1, ge=0, lt=2**32)

    @model_validator(mode="after")
    def _checks(self):
        from datetime import date
        try:
            date.fromisoformat(self.start)
        except ValueError:
            raise ValueError("The start date must be written as YYYY-MM-DD.") from None
        names = [x.name for x in self.scenarios]
        if len(set(names)) != len(names):
            raise ValueError("Give each scenario its own name.")
        if any(n.startswith("Baseline") for n in names):
            raise ValueError("The baseline is added for you; pick another name.")
        for k, (lo, hi) in self.ranges.items():
            if lo > hi:
                raise ValueError(f"The range for '{k}' has its low value above its high value.")
        return self


SPECS["scenarios"] = ScenarioSpec
