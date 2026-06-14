"""Pure geometry utilities used by routing and fuel optimization."""

from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt
from typing import Iterable, Sequence

from .constants import EARTH_RADIUS_MILES


@dataclass(frozen=True)
class GeoPoint:
    """Latitude/longitude pair."""

    latitude: float
    longitude: float

    def as_tuple(self) -> tuple[float, float]:
        return self.latitude, self.longitude


@dataclass(frozen=True)
class GeoBoundingBox:
    """Simple bounding box for fast candidate filtering."""

    min_latitude: float
    max_latitude: float
    min_longitude: float
    max_longitude: float


def haversine_miles(start: GeoPoint, end: GeoPoint) -> float:
    """Calculate the great-circle distance between two points in miles."""

    lat1 = radians(start.latitude)
    lon1 = radians(start.longitude)
    lat2 = radians(end.latitude)
    lon2 = radians(end.longitude)

    d_lat = lat2 - lat1
    d_lon = lon2 - lon1
    a = sin(d_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(d_lon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(a))


def bounding_box(latitude: float, longitude: float, radius_miles: float) -> GeoBoundingBox:
    """Build a bounding box around a coordinate using the given radius."""

    lat_delta = radius_miles / 69.0
    lon_scale = max(cos(radians(latitude)), 0.25)
    lon_delta = radius_miles / (69.172 * lon_scale)
    return GeoBoundingBox(
        min_latitude=latitude - lat_delta,
        max_latitude=latitude + lat_delta,
        min_longitude=longitude - lon_delta,
        max_longitude=longitude + lon_delta,
    )


def decode_polyline(encoded: str, precision: int = 6) -> list[GeoPoint]:
    """Decode an encoded polyline string into a list of GeoPoint objects."""

    index = 0
    latitude = 0
    longitude = 0
    factor = 10**precision
    points: list[GeoPoint] = []

    while index < len(encoded):
        for is_latitude in (True, False):
            shift = 0
            result = 0
            while True:
                if index >= len(encoded):
                    raise ValueError("Invalid polyline encoding.")
                char = ord(encoded[index]) - 63
                index += 1
                result |= (char & 0x1F) << shift
                shift += 5
                if char < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else (result >> 1)
            if is_latitude:
                latitude += delta
            else:
                longitude += delta
        points.append(GeoPoint(latitude / factor, longitude / factor))

    return points


def route_distance_miles(points: Sequence[GeoPoint]) -> float:
    """Measure total route length from a sequence of points."""

    if len(points) < 2:
        return 0.0
    return sum(haversine_miles(start, end) for start, end in zip(points, points[1:]))


def point_at_distance(points: Sequence[GeoPoint], target_distance_miles: float) -> GeoPoint:
    """Interpolate a point along the route at the requested distance."""

    if not points:
        raise ValueError("At least one point is required.")
    if len(points) == 1 or target_distance_miles <= 0:
        return points[0]

    travelled = 0.0
    for start, end in zip(points, points[1:]):
        segment = haversine_miles(start, end)
        if segment == 0:
            continue
        next_travelled = travelled + segment
        if next_travelled >= target_distance_miles:
            ratio = max(min((target_distance_miles - travelled) / segment, 1.0), 0.0)
            return GeoPoint(
                latitude=start.latitude + (end.latitude - start.latitude) * ratio,
                longitude=start.longitude + (end.longitude - start.longitude) * ratio,
            )
        travelled = next_travelled

    return points[-1]


def checkpoint_starts(total_distance_miles: float, interval_miles: float) -> list[float]:
    """Return the distances from the origin where a refuel decision is needed."""

    if total_distance_miles <= 0:
        return [0.0]

    starts = [0.0]
    distance = interval_miles
    while distance < total_distance_miles:
        starts.append(round(distance, 6))
        distance += interval_miles
    return starts

