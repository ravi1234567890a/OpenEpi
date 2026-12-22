"""Synthetic populations: people with ages, households, schools and workplaces.

Each person belongs to a household, a neighbourhood, and (by age) a school or a workplace. Age
structure comes from UN projections for the chosen country and year, and household sizes from the
UN household survey compilation. Nobody in it is a real person: the people are drawn at random to
match those published distributions.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..data.world import age_bands, country

#: Rough sizes of the places people meet, used when the user gives no other value.
DEFAULTS = {"school_size": 500, "class_size": 25, "workplace_size": 20,
            "neighbourhood_size": 500}
#: Where transmission happens. Schools hold classrooms; closing one empties the other.
SETTINGS = ("household", "classroom", "workplace", "neighbourhood")


@dataclass
class Population:
    """Ages and group memberships. Group number -1 means the person is in no group of that kind."""

    age: np.ndarray
    household: np.ndarray
    school: np.ndarray
    classroom: np.ndarray
    workplace: np.ndarray
    neighbourhood: np.ndarray
    country: str
    year: int
    counts: dict[str, int]

    def __len__(self) -> int:
        return len(self.age)

    def group(self, setting: str) -> np.ndarray:
        return getattr(self, setting)

    def describe(self) -> dict:
        band = np.clip(self.age // 5, 0, 20).astype(int)
        sizes = np.bincount(self.household)
        return {
            "people": len(self), "country": self.country, "year": self.year,
            "mean_age": float(self.age.mean()),
            "age_counts": np.bincount(band, minlength=21).tolist(),
            "households": int(self.counts["households"]),
            "mean_household_size": float(sizes.mean()),
            "household_sizes": np.bincount(sizes, minlength=12)[1:12].tolist(),
            "schools": int(self.counts["schools"]), "classes": int(self.counts["classes"]),
            "mean_class_size": float(np.mean(np.bincount(self.classroom[self.classroom >= 0])))
            if self.counts["classes"] else 0.0,
            "workplaces": int(self.counts["workplaces"]),
            "in_school": int((self.school >= 0).sum()), "in_work": int((self.workplace >= 0).sum()),
            "mean_school_size": float(np.mean(np.bincount(self.school[self.school >= 0])))
            if self.counts["schools"] else 0.0,
            "mean_workplace_size": float(np.mean(np.bincount(self.workplace[self.workplace >= 0])))
            if self.counts["workplaces"] else 0.0,
        }


def _household_sizes(n: int, mean: float, rng) -> np.ndarray:
    """Household sizes with the given mean: one person plus a Poisson number of others.

    This gives a shape close to published household surveys: a peak at two people and a long thin
    tail, rather than the mostly-single-person homes a geometric draw would produce.
    """
    mean = float(np.clip(mean, 1.05, 12.0))
    sizes = 1 + rng.poisson(mean - 1, size=int(n / mean * 1.3) + 10)
    sizes = np.minimum(sizes, 30)
    keep = np.searchsorted(np.cumsum(sizes), n) + 1
    sizes = sizes[:keep]
    over = int(sizes.sum() - n)
    # Trim the last household so the total is exact.
    if over > 0:
        sizes[-1] = max(1, sizes[-1] - over)
        if sizes.sum() > n:
            sizes = sizes[:-1]
            sizes[-1] += n - sizes.sum()
    elif over < 0:
        sizes[-1] += -over
    return sizes[sizes > 0]


def make_population(people: int, country_code: str = "USA", year: int = 2025,
                    school_size: int = DEFAULTS["school_size"],
                    class_size: int = DEFAULTS["class_size"],
                    workplace_size: int = DEFAULTS["workplace_size"],
                    neighbourhood_size: int = DEFAULTS["neighbourhood_size"],
                    employment: float = 0.72, household_size: float | None = None,
                    seed: int = 0) -> Population:
    """Build a population of ``people`` with the age structure of a country in a year."""
    if not 100 <= people <= 50_000_000:
        raise ValueError("Choose between 100 and 50 million people.")
    if not 2 <= school_size <= 5000 or not 2 <= workplace_size <= 5000:
        raise ValueError("School and workplace sizes must be between 2 and 5,000.")
    if not 0 <= employment <= 1:
        raise ValueError("The share in work must be between 0 and 1.")
    rng = np.random.default_rng(seed)
    info = country(country_code)
    shares = np.asarray(info["age_shares"](year), dtype=float)

    # Ages: pick a band, then a year inside it.
    bands = rng.choice(len(shares), size=people, p=shares / shares.sum())
    age = np.minimum(bands * 5 + rng.integers(0, 5, people), 100).astype(np.int16)

    # Households: children are placed with adults where possible, so ages inside a home are mixed.
    sizes = _household_sizes(people, household_size or info["household_size"], rng)
    household = np.repeat(np.arange(len(sizes), dtype=np.int32), sizes)
    adult = np.flatnonzero(age >= 20)
    child = np.flatnonzero(age < 20)
    first = np.concatenate([[0], np.cumsum(sizes)[:-1]])
    order = np.empty(people, dtype=np.int64)
    n_adult = min(len(adult), len(sizes))
    order[first[:n_adult]] = rng.permutation(adult)[:n_adult]
    rest = np.setdiff1d(np.arange(people), order[first[:n_adult]], assume_unique=False)
    spare = np.flatnonzero(~np.isin(np.arange(people), first[:n_adult]))
    order[spare] = rng.permutation(rest)
    age = age[order]
    del adult, child, rest

    # Pupils are sorted by age, split into schools, then into classes of one age within a school.
    school = np.full(people, -1, dtype=np.int32)
    classroom = np.full(people, -1, dtype=np.int32)
    at_school = np.flatnonzero((age >= 5) & (age < 19))
    n_schools = max(1, round(len(at_school) / school_size))
    n_classes = 0
    if len(at_school):
        by_age = at_school[np.argsort(age[at_school], kind="stable")]
        school[by_age] = np.minimum((np.arange(len(by_age)) * n_schools) // len(by_age),
                                    n_schools - 1)
        key = school[by_age].astype(np.int64) * 100 + age[by_age]
        start = np.flatnonzero(np.concatenate([[True], key[1:] != key[:-1]]))
        group = np.repeat(np.arange(len(start)), np.diff(np.append(start, len(by_age))))
        within = np.arange(len(by_age)) - start[group]
        per_class = np.maximum(1, np.round(np.diff(np.append(start, len(by_age)))
                                           / np.maximum(1, np.round(np.diff(np.append(start, len(by_age)))
                                                                    / class_size))).astype(int))
        offset = np.concatenate([[0], np.cumsum(np.ceil(np.diff(np.append(start, len(by_age)))
                                                        / per_class).astype(int))])
        classroom[by_age] = offset[group] + within // per_class[group]
        n_classes = int(classroom.max()) + 1

    workplace = np.full(people, -1, dtype=np.int32)
    working_age = np.flatnonzero((age >= 19) & (age < 66))
    at_work = working_age[rng.random(len(working_age)) < employment]
    n_work = max(1, round(len(at_work) / workplace_size))
    if len(at_work):
        workplace[at_work] = rng.integers(0, n_work, len(at_work))

    # Neighbourhoods keep households together, so people living together share one.
    per = max(1, round(neighbourhood_size / max(sizes.mean(), 1)))
    neighbourhood = (household // per).astype(np.int32)
    return Population(age, household, school, classroom, workplace, neighbourhood, country_code,
                      year,
                      {"households": len(sizes), "classes": n_classes,
                       "schools": n_schools if len(at_school) else 0,
                       "workplaces": n_work if len(at_work) else 0,
                       "neighbourhoods": int(neighbourhood.max()) + 1})


def _group_counts(pop: Population, setting: str, bands: int):
    if setting not in SETTINGS:
        raise ValueError(f"No contacts are defined for '{setting}'.")
    g = pop.group(setting)
    band = np.minimum(pop.age // 5, bands - 1).astype(int)
    inside = g >= 0
    counts = np.zeros((int(g.max()) + 1 if inside.any() else 1, bands))
    np.add.at(counts, (g[inside], band[inside]), 1)
    everyone = np.bincount(band, minlength=bands)
    return counts, everyone


def contact_matrix(pop: Population, setting: str, bands: int = 16) -> np.ndarray:
    """Contacts per day by age band, counting everyone in a shared group as a contact."""
    counts, everyone = _group_counts(pop, setting, bands)
    total = counts.T @ counts - np.diag(counts.sum(axis=0))
    return total / np.maximum(everyone, 1)[:, None]


def transmission_matrix(pop: Population, setting: str, bands: int = 16,
                        household_exponent: float = 0.5) -> np.ndarray:
    """People of each age one infectious person reaches per day, per unit of transmission rate.

    This is not a plain count of contacts. In a class, a workplace or a neighbourhood, a person's
    chance of meeting any particular other member falls as the group grows, so the group's size
    divides the count; in a household it falls more slowly. These are exactly the rules the
    person-by-person model uses, which is what keeps the two models describing one society.
    """
    counts, everyone = _group_counts(pop, setting, bands)
    size = counts.sum(axis=1)
    if setting == "household":
        denom = np.maximum(size - 1, 1) ** household_exponent
    else:
        denom = np.maximum(size, 1)
    scaled = counts / denom[:, None]
    total = counts.T @ scaled - np.diag(scaled.sum(axis=0))
    # Reciprocity: the total reach from age a to age b must equal the reach from b to a.
    total = (total + total.T) / 2
    return total / np.maximum(everyone, 1)[:, None]


def age_band_sizes(pop: Population, bands: int = 16) -> np.ndarray:
    return np.bincount(np.minimum(pop.age // 5, bands - 1).astype(int), minlength=bands)


__all__ = ["Population", "make_population", "contact_matrix", "transmission_matrix",
           "age_band_sizes", "SETTINGS",
           "DEFAULTS", "age_bands"]
