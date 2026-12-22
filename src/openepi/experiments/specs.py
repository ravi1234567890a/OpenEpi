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


class SimulateSpec(Spec):
    """Solve a model, optionally with random runs alongside."""

    model: str = "seir"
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
    likelihood: Literal["negbin", "poisson"] = "negbin"
    bayes: bool = True
    chains: int = Field(32, ge=8, le=64)
    iterations: int = Field(1500, ge=200, le=6000)
    seed: int = Field(1, ge=0, lt=2**32)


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
