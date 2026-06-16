"""Tests for the public API layer."""

from __future__ import annotations

from unittest.mock import patch

from rest_framework.test import APIClient

from apps.routing.services.route_service import RouteDataNotReadyError


def test_route_endpoint_returns_service_payload() -> None:
    client = APIClient()
    payload = {
        "distance_miles": 800.0,
        "fuel_needed_gallons": 80.0,
        "total_fuel_cost": 265.0,
        "fuel_stops": [],
        "route": {"geometry": "encoded-polyline"},
    }

    with patch("apps.routing.api.views.RoutePlanningService.plan_route", return_value=payload) as plan_route:
        response = client.post(
            "/api/v1/route/",
            {"start": "Dallas, TX", "destination": "Phoenix, AZ"},
            format="json",
        )

    assert response.status_code == 200
    assert response.json() == payload
    plan_route.assert_called_once_with(start="Dallas, TX", destination="Phoenix, AZ")


def test_route_endpoint_returns_503_when_fuel_data_is_missing() -> None:
    client = APIClient()

    with patch(
        "apps.routing.api.views.RoutePlanningService.plan_route",
        side_effect=RouteDataNotReadyError(
            "Fuel station data is not ready yet. Run migrations and import the CSV before calling this endpoint."
        ),
    ):
        response = client.post(
            "/api/v1/route/",
            {"start": "Dallas, TX", "destination": "Phoenix, AZ"},
            format="json",
        )

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Fuel station data is not ready yet. Run migrations and import the CSV before calling this endpoint."
    )
