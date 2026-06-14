"""Tests for pure geometry helpers."""

from __future__ import annotations

import pytest

from apps.routing.services.geometry import GeoPoint, checkpoint_starts, haversine_miles, point_at_distance


def test_haversine_returns_zero_for_identical_points() -> None:
    point = GeoPoint(32.0, -97.0)
    assert haversine_miles(point, point) == pytest.approx(0.0)


def test_checkpoint_starts_generate_segment_boundaries() -> None:
    assert checkpoint_starts(1542.8, 500.0) == [0.0, 500.0, 1000.0, 1500.0]


def test_point_at_distance_interpolates_along_route() -> None:
    points = [GeoPoint(0.0, 0.0), GeoPoint(0.0, 10.0)]
    halfway = point_at_distance(points, haversine_miles(points[0], points[1]) / 2)

    assert halfway.latitude == pytest.approx(0.0, abs=1e-6)
    assert halfway.longitude == pytest.approx(5.0, abs=0.2)

