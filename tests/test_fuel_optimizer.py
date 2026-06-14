"""Tests for station selection and cost planning."""

from __future__ import annotations

import pytest

from apps.routing.services.fuel_optimizer import FuelOptimizer
from apps.routing.services.geometry import GeoPoint
from apps.routing.services.repositories import FuelStationSnapshot


def make_station(
    station_name: str,
    city: str,
    state: str,
    price: float,
    latitude: float,
    longitude: float,
) -> FuelStationSnapshot:
    return FuelStationSnapshot(
        id=1,
        source_id="1",
        station_name=station_name,
        address="100 Main St",
        city=city,
        state=state,
        country_code="US",
        latitude=latitude,
        longitude=longitude,
        retail_price=price,
    )


def test_build_plan_chooses_cheapest_station_near_each_checkpoint() -> None:
    optimizer = FuelOptimizer(max_range_miles=500.0, miles_per_gallon=10.0, search_radius_miles=50.0)
    route_points = [GeoPoint(0.0, 0.0), GeoPoint(0.0, 10.0)]
    stations = [
        make_station("Start Expensive", "Origin", "TX", 4.00, 0.0, 0.20),
        make_station("Start Cheap", "Origin", "TX", 3.50, 0.0, 0.10),
        make_station("Mid Expensive", "Midway", "TX", 3.20, 0.0, 7.40),
        make_station("Mid Cheap", "Midway", "TX", 3.00, 0.0, 7.30),
    ]

    stops = optimizer.build_plan(route_points, 800.0, stations)

    assert len(stops) == 2
    assert stops[0].station_name == "Start Cheap"
    assert stops[1].station_name == "Mid Cheap"
    assert stops[0].gallons == pytest.approx(50.0)
    assert stops[1].gallons == pytest.approx(30.0)
    assert stops[0].cost == pytest.approx(175.0)
    assert stops[1].cost == pytest.approx(90.0)

