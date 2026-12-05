"""Descriptive statistics of one hour of readings (Vision & Scope, BL-1)."""

import statistics
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Description:
    """Statistics of a sample; values are ``None`` when the sample is empty."""

    count: int
    minimum: float | None
    maximum: float | None
    mean: float | None
    median: float | None
    std: float | None
    completeness: float


def describe(values: Sequence[float], expected_count: int) -> Description:
    """Return n, min, max, mean, median, standard deviation and completeness C = n / n_expected.

    The sample standard deviation is used because one hour of readings is a
    sample of the continuous signal; a single reading has no spread, so σ = 0.
    Completeness is capped at 1 because a node may send extra readings out of
    schedule when a local threshold is crossed.
    """
    if expected_count <= 0:
        raise ValueError("expected_count must be positive")
    count = len(values)
    completeness = min(1.0, count / expected_count)
    if count == 0:
        return Description(0, None, None, None, None, None, completeness)
    return Description(
        count=count,
        minimum=min(values),
        maximum=max(values),
        mean=statistics.fmean(values),
        median=statistics.median(values),
        std=statistics.stdev(values) if count > 1 else 0.0,
        completeness=completeness,
    )
