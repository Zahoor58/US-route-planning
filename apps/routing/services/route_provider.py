"""Route fetching from the public OSRM routing service."""

from __future__ import annotations

from dataclasses import dataclass

import requests
from django.conf import settings

from .constants import METERS_PER_MILE
from .geometry import GeoPoint, decode_polyline
from .geocoding import ResolvedLocation


@dataclass(frozen=True)
class RouteResult:
    """Route data returned from the routing provider."""

    distance_miles: float
    geometry: str
    points: list[GeoPoint]
    duration_seconds: float | None = None


class RoutingServiceError(Exception):
    """Base error for routing provider failures."""


class RouteNotFoundError(RoutingServiceError):
    """Raised when OSRM cannot provide a route."""


class OSRMRouteProvider:
    """Fetch a driving route from the OSRM demo server."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.base_url = (base_url or settings.OSRM_BASE_URL).rstrip("/")
        self.timeout_seconds = timeout_seconds or settings.ROUTING_REQUEST_TIMEOUT_SECONDS
        self.session = session or requests.Session()

    def get_route(self, start: ResolvedLocation, destination: ResolvedLocation) -> RouteResult:
        """Get a single driving route between two resolved locations."""

        url = (
            f"{self.base_url}/route/v1/driving/"
            f"{start.longitude:.6f},{start.latitude:.6f};"
            f"{destination.longitude:.6f},{destination.latitude:.6f}"
        )
        try:
            response = self.session.get(
                url,
                params={
                    "overview": "full",
                    "geometries": "polyline6",
                    "steps": "false",
                    "alternatives": "false",
                    "annotations": "false",
                },
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:  # pragma: no cover - network failures are mocked in tests.
            raise RoutingServiceError(f"OSRM request failed: {exc}") from exc
        except ValueError as exc:  # pragma: no cover - invalid JSON is rare.
            raise RoutingServiceError("OSRM returned invalid JSON.") from exc

        if payload.get("code") != "Ok" or not payload.get("routes"):
            raise RouteNotFoundError(
                f"OSRM could not find a route between {start.display_name} and {destination.display_name}."
            )

        route = payload["routes"][0]
        geometry = route["geometry"]
        points = decode_polyline(geometry, precision=6)
        if not points:
            raise RoutingServiceError("OSRM returned an empty geometry.")

        return RouteResult(
            distance_miles=float(route["distance"]) / METERS_PER_MILE,
            geometry=geometry,
            points=points,
            duration_seconds=float(route.get("duration")) if route.get("duration") is not None else None,
        )
