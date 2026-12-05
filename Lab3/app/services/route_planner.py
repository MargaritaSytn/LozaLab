"""Order of visiting plots in a field round (Vision & Scope, BL-7).

The exact shortest path is the travelling salesman problem, which is NP-hard.
A round has a few dozen plots at most, so a fast heuristic is enough: the
nearest neighbour gives a good start and 2-opt removes its crossings.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

EARTH_RADIUS_KM = 6371.0088  # mean radius of the WGS 84 ellipsoid
IMPROVEMENT_EPSILON_KM = 1e-9  # ignore float noise, otherwise 2-opt could loop forever

Point = tuple[float, float]  # (latitude, longitude) in degrees


@dataclass(frozen=True)
class Stop:
    """A task to visit, placed at the centre of its plot."""

    task_id: int
    point: Point
    critical: bool


def haversine_km(a: Point, b: Point) -> float:
    """Great-circle distance: d = 2R·asin(√(sin²(Δφ/2) + cos φ₁·cos φ₂·sin²(Δλ/2)))."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def path_length(points: Sequence[Point]) -> float:
    """Length of an open path through the points in the given order."""
    return sum(haversine_km(a, b) for a, b in zip(points, points[1:], strict=False))


def nearest_neighbour(points: Sequence[Point], start: Point) -> list[int]:
    """Indices of ``points`` in the order "always go to the closest unvisited one"."""
    remaining = set(range(len(points)))
    order = []
    current = start
    while remaining:
        closest = min(remaining, key=lambda index: haversine_km(current, points[index]))
        order.append(closest)
        remaining.remove(closest)
        current = points[closest]
    return order


def two_opt(path: list[Point]) -> list[Point]:
    """Reverse segments while that shortens the path; the first point stays in place.

    For an open path reversing ``path[i..j]`` changes only two edges:
    (i−1, i) and (j, j+1) become (i−1, j) and (i, j+1); the last point has
    no following edge.
    """
    best = list(path)
    improved = True
    while improved:
        improved = False
        for i in range(1, len(best) - 1):
            for j in range(i + 1, len(best)):
                after_j = best[j + 1] if j + 1 < len(best) else None
                old = haversine_km(best[i - 1], best[i]) + _edge(best[j], after_j)
                new = haversine_km(best[i - 1], best[j]) + _edge(best[i], after_j)
                if new < old - IMPROVEMENT_EPSILON_KM:
                    best[i : j + 1] = reversed(best[i : j + 1])
                    improved = True
    return best


def _edge(a: Point, b: Point | None) -> float:
    return 0.0 if b is None else haversine_km(a, b)


def optimize_group(stops: Sequence[Stop], start: Point | None) -> list[Stop]:
    """Nearest neighbour followed by 2-opt for one group of stops.

    Without a start point the round begins at the first (most urgent) stop.
    """
    if not stops:
        return []
    if start is None:
        return [stops[0], *optimize_group(stops[1:], stops[0].point)]
    order = [stops[index] for index in nearest_neighbour([stop.point for stop in stops], start)]
    by_point: dict[Point, list[Stop]] = {}
    for stop in order:
        by_point.setdefault(stop.point, []).append(stop)
    path = two_opt([start, *(stop.point for stop in order)])[1:]
    # Several tasks may share a plot centre; they are visited one after another.
    return [by_point[point].pop(0) for point in path]


def plan_route(stops: Sequence[Stop], start: Point | None = None) -> list[Stop]:
    """Critical stops first, then the rest, each part ordered by distance."""
    critical = optimize_group([stop for stop in stops if stop.critical], start)
    after_critical = critical[-1].point if critical else start
    others = optimize_group([stop for stop in stops if not stop.critical], after_critical)
    return critical + others
