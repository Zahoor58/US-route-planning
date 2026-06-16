"""Tests for the top-level route planning service."""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from django.core.cache import cache
from django.db.utils import OperationalError

from apps.routing.services.fuel_optimizer import FuelOptimizer
from apps.routing.services.geometry import GeoPoint
from apps.routing.services.geocoding import ResolvedLocation
from apps.routing.services.repositories import FuelStationSnapshot
from apps.routing.services.route_provider import RouteResult
from apps.routing.services.route_service import RouteDataNotReadyError, RoutePlanningService


@dataclass
class FakeGeocoder:
    calls: list[tuple[str, str | None]]

    def geocode(self, query: str, countrycodes: str | None = None) -> ResolvedLocation:
        self.calls.append((query, countrycodes))
        if "Dallas" in query:
            return ResolvedLocation(
                query=query,
                display_name="Dallas, TX",
                latitude=32.7767,
                longitude=-96.7970,
                source="fake",
                country_code="US",
            )
        return ResolvedLocation(
            query=query,
            display_name="Phoenix, AZ",
            latitude=33.4484,
            longitude=-112.0740,
            source="fake",
            country_code="US",
        )


@dataclass
class FakeRoutingProvider:
    calls: list[tuple[ResolvedLocation, ResolvedLocation]]

    def get_route(self, start: ResolvedLocation, destination: ResolvedLocation) -> RouteResult:
        self.calls.append((start, destination))
        return RouteResult(
            distance_miles=800.0,
            geometry="encoded-polyline",
            points=[GeoPoint(0.0, 0.0), GeoPoint(0.0, 10.0)],
        )


@dataclass
class FakeRepository:
    stations: list[FuelStationSnapshot]
    load_calls: int = 0
    version_calls: int = 0

    def current_version(self) -> int:
        self.version_calls += 1
        return 1

    def load_all(self, allowed_country_codes=("US",)) -> list[FuelStationSnapshot]:
        self.load_calls += 1
        return self.stations


@dataclass
class BrokenRepository:
    version_calls: int = 0
    load_calls: int = 0

    def current_version(self) -> int:
        self.version_calls += 1
        return 1

    def load_all(self, allowed_country_codes=("US",)) -> list[FuelStationSnapshot]:
        self.load_calls += 1
        raise OperationalError("no such table: routing_fuelstation")


def make_station(station_name: str, price: float, longitude: float) -> FuelStationSnapshot:
    return FuelStationSnapshot(
        id=1,
        source_id="1",
        station_name=station_name,
        address="100 Main St",
        city="Test City",
        state="TX",
        country_code="US",
        latitude=0.0,
        longitude=longitude,
        retail_price=price,
    )


def test_route_planning_service_caches_result() -> None:
    cache.clear()
    geocoder = FakeGeocoder(calls=[])
    routing_provider = FakeRoutingProvider(calls=[])
    repository = FakeRepository(
        stations=[
            make_station("Start Cheap", 3.50, 0.10),
            make_station("Mid Cheap", 3.00, 7.30),
        ]
    )
    optimizer = FuelOptimizer(max_range_miles=500.0, miles_per_gallon=10.0, search_radius_miles=50.0)
    service = RoutePlanningService(
        geocoder=geocoder,
        routing_provider=routing_provider,
        station_repository=repository,
        optimizer=optimizer,
    )

    first = service.plan_route("Dallas, TX", "Phoenix, AZ")
    second = service.plan_route("Dallas, TX", "Phoenix, AZ")

    assert first == second
    assert first["route"]["geometry"] == "encoded-polyline"
    assert len(first["fuel_stops"]) == 2
    assert geocoder.calls == [("Dallas, TX", "us"), ("Phoenix, AZ", "us")]
    assert len(routing_provider.calls) == 1
    assert repository.load_calls == 1


def test_route_planning_service_fails_fast_when_fuel_data_is_missing() -> None:
    cache.clear()
    geocoder = FakeGeocoder(calls=[])
    routing_provider = FakeRoutingProvider(calls=[])
    repository = BrokenRepository()
    optimizer = FuelOptimizer(max_range_miles=500.0, miles_per_gallon=10.0, search_radius_miles=50.0)
    service = RoutePlanningService(
        geocoder=geocoder,
        routing_provider=routing_provider,
        station_repository=repository,
        optimizer=optimizer,
    )

    with pytest.raises(RouteDataNotReadyError, match="Run migrations and import the CSV"):
        service.plan_route("Dallas, TX", "Phoenix, AZ")

    assert geocoder.calls == []
    assert routing_provider.calls == []
    assert repository.load_calls == 1
