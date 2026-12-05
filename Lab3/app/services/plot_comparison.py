"""Comparison of plots with each other and with previous seasons (Vision & Scope, BL-3)."""

import statistics
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

# With two plots each one is exactly one σ away from the mean, so a z-score
# says nothing; three plots is the smallest group where an outlier is visible.
MIN_PLOTS_FOR_COMPARISON = 3


@dataclass(frozen=True)
class Standardized[KeyT: Hashable]:
    """Farm mean μ, spread σ and the z-score of every plot for one hour."""

    mean: float
    std: float
    z_scores: dict[KeyT, float]


@dataclass(frozen=True)
class SeasonalNorm:
    """Mean and σ of a metric in the same calendar week of previous seasons."""

    mean: float
    std: float
    seasons: int
    sample_count: int


def standardize[KeyT: Hashable](values: Mapping[KeyT, float]) -> Standardized[KeyT] | None:
    """z_p = (x_p − μ) / σ over the plots that have data; ``None`` if there are too few.

    σ is the population standard deviation because all plots of the farm are
    compared, not a sample of them. When all plots are equal, every z is 0.
    """
    if len(values) < MIN_PLOTS_FOR_COMPARISON:
        return None
    mean = statistics.fmean(values.values())
    std = statistics.pstdev(values.values(), mu=mean)
    z_scores = {key: (value - mean) / std if std else 0.0 for key, value in values.items()}
    return Standardized(mean=mean, std=std, z_scores=z_scores)


def seasonal_norm(samples_by_season: Mapping[int, Sequence[float]]) -> SeasonalNorm | None:
    """Pool hourly values of the same week from every previous season that has data."""
    seasons = [values for values in samples_by_season.values() if values]
    pooled = [value for values in seasons for value in values]
    if not pooled:
        return None
    return SeasonalNorm(
        mean=statistics.fmean(pooled),
        std=statistics.stdev(pooled) if len(pooled) > 1 else 0.0,
        seasons=len(seasons),
        sample_count=len(pooled),
    )


def sigma_deviation(value: float, norm: SeasonalNorm) -> float | None:
    """How many seasonal σ a value lies from the norm; undefined when the norm has no spread."""
    if norm.std == 0:
        return None
    return (value - norm.mean) / norm.std


def same_week_start(day: date, season: int) -> date | None:
    """Monday of the ISO week of ``day`` in another year (``None`` if that year has no week 53)."""
    week = day.isocalendar().week
    try:
        return date.fromisocalendar(season, week, 1)
    except ValueError:
        return None
