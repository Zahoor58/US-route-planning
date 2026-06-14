"""Fuel stop selection and trip cost calculation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from django.conf import settings

from .geometry import GeoPoint, bounding_box, checkpoint_starts, haversine_miles, point_at_distance
from .repositories import FuelStationSnapshot


@dataclass(frozen=True)
class FuelStopPlan:
    """A single planned fuel stop."""

    stop_number: int
    station_name: str
    city: str
    state: str
    price_per_gallon: float
    gallons: float
    cost: float
    latitude: float
    longitude: float
    segment_distance_miles: float

    def as_response(self) -> dict[str, float | int | str]:
        return {
            "stop_number": self.stop_number,
            "station_name": self.station_name,
            "city": self.city,
            "state": self.state,
            "price_per_gallon": round(self.price_per_gallon, 4),
            "gallons": round(self.gallons, 2),
            "cost": round(self.cost, 2),
            "latitude": round(self.latitude, 6),
            "longitude": round(self.longitude, 6),
        }


class FuelPlanningError(Exception):
    """Raised when the optimizer cannot build a plan."""


class FuelOptimizer:
    """Choose the cheapest reachable station around each route checkpoint."""

    def __init__(
        self,
        max_range_miles: float | None = None,
        miles_per_gallon: float | None = None,
        search_radius_miles: float | None = None,
    ) -> None:
        self.max_range_miles = max_range_miles or settings.VEHICLE_MAX_RANGE_MILES
        self.miles_per_gallon = miles_per_gallon or settings.VEHICLE_MPG
        self.search_radius_miles = search_radius_miles or settings.FUEL_SEARCH_RADIUS_MILES

    def build_plan(
        self,
        route_points: Sequence[GeoPoint],
        route_distance_miles: float,
        stations: Sequence[FuelStationSnapshot],
    ) -> list[FuelStopPlan]:
        """Build a stop plan for the given route and stations."""

        if not stations:
            raise FuelPlanningError("No fuel stations are available for route planning.")

        stop_plans: list[FuelStopPlan] = []
        starts = checkpoint_starts(route_distance_miles, self.max_range_miles)
        for stop_number, start_distance in enumerate(starts, start=1):
            next_distance = min(start_distance + self.max_range_miles, route_distance_miles)
            segment_distance = max(next_distance - start_distance, 0.0)
            checkpoint = point_at_distance(route_points, start_distance)
            station, _station_distance = self._select_station(checkpoint, stations)

            gallons = segment_distance / self.miles_per_gallon
            cost = gallons * station.retail_price
            stop_plans.append(
                FuelStopPlan(
                    stop_number=stop_number,
                    station_name=station.station_name,
                    city=station.city,
                    state=station.state,
                    price_per_gallon=station.retail_price,
                    gallons=gallons,
                    cost=cost,
                    latitude=station.latitude,
                    longitude=station.longitude,
                    segment_distance_miles=segment_distance,
                )
            )

        return stop_plans

    def _select_station(
        self,
        checkpoint: GeoPoint,
        stations: Sequence[FuelStationSnapshot],
    ) -> tuple[FuelStationSnapshot, float]:
        """Choose the cheapest station near a checkpoint."""

        for radius in (
            self.search_radius_miles,
            75.0,
            100.0,
            150.0,
            250.0,
        ):
            candidates = list(self._candidates_within_radius(checkpoint, stations, radius))
            if candidates:
                return min(candidates, key=lambda item: (item[0].retail_price, item[1]))

        nearest = min(
            ((station, haversine_miles(checkpoint, station.as_point())) for station in stations),
            key=lambda item: (item[1], item[0].retail_price),
        )
        return nearest

    def _candidates_within_radius(
        self,
        checkpoint: GeoPoint,
        stations: Sequence[FuelStationSnapshot],
        radius_miles: float,
    ) -> Iterable[tuple[FuelStationSnapshot, float]]:
        """Yield stations that are within the given radius of a checkpoint."""

        bounds = bounding_box(checkpoint.latitude, checkpoint.longitude, radius_miles)
        for station in stations:
            if not (
                bounds.min_latitude <= station.latitude <= bounds.max_latitude
                and bounds.min_longitude <= station.longitude <= bounds.max_longitude
            ):
                continue
            distance = haversine_miles(checkpoint, station.as_point())
            if distance <= radius_miles:
                yield station, distance
