"""Geometry helpers for plot contours (GeoJSON, WGS 84)."""

import math
from itertools import pairwise

EARTH_RADIUS_M = 6_371_008.8
Ring = list[tuple[float, float]] | list[list[float]]


def _project(ring: Ring) -> list[tuple[float, float]]:
    """Equirectangular projection around the ring's mean latitude, in metres.

    The error is negligible for plots of a few hectares, which is enough for
    centroids and areas shown in the user interface.
    """
    mean_lat = math.radians(sum(point[1] for point in ring) / len(ring))
    scale_x = EARTH_RADIUS_M * math.cos(mean_lat)
    return [(math.radians(lon) * scale_x, math.radians(lat) * EARTH_RADIUS_M) for lon, lat in ring]


def ring_area_ha(ring: Ring) -> float:
    """Area of a closed ring in hectares (shoelace formula on projected points)."""
    points = _project(ring)
    twice_area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in pairwise(points))
    return abs(twice_area) / 2 / 10_000


def ring_centroid(ring: Ring) -> tuple[float, float]:
    """Centroid (lat, lon) of a closed ring; falls back to the vertex mean for degenerate rings."""
    twice_area = 0.0
    cx = cy = 0.0
    for (x1, y1), (x2, y2) in pairwise(ring):
        cross = x1 * y2 - x2 * y1
        twice_area += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(twice_area) < 1e-15:
        vertices = ring[:-1]
        return (
            sum(point[1] for point in vertices) / len(vertices),
            sum(point[0] for point in vertices) / len(vertices),
        )
    return cy / (3 * twice_area), cx / (3 * twice_area)
