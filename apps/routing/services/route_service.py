"""High-level orchestration for route planning."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db.utils import OperationalError

from .fuel_optimizer import FuelOptimizer, FuelStopPlan, FuelPlanningError
from .geocoding import (
    GeocodingError,
    LocationNotFoundError,
    NominatimGeocoder,
    normalize_text,
)
from .repositories import FuelStationRepository
from .route_provider import OSRMRouteProvider, RouteNotFoundError, RoutingServiceError


class RoutePlanningServiceError(Exception):
    """Base error for route planning."""


class RouteGeocodingError(RoutePlanningServiceError):
    """Raised when an input location cannot be geocoded."""


class RouteRoutingError(RoutePlanningServiceError):
    """Raised when the routing provider cannot calculate the route."""


class RouteDataNotReadyError(RoutePlanningServiceError):
    """Raised when fuel station data has not been loaded yet."""


@dataclass(frozen=True)
class RoutePlan:
    """Final route plan returned to the API."""

    distance_miles: float
    fuel_needed_gallons: float
    total_fuel_cost: float
    fuel_stops: list[FuelStopPlan]
    route_geometry: str

    def as_response(self) -> dict[str, Any]:
        return {
            "distance_miles": round(self.distance_miles, 1),
            "fuel_needed_gallons": round(self.fuel_needed_gallons, 2),
            "total_fuel_cost": round(self.total_fuel_cost, 2),
            "fuel_stops": [stop.as_response() for stop in self.fuel_stops],
            "route": {
                "geometry": self.route_geometry,
            },
        }


class RoutePlanningService:
    """Coordinate geocoding, routing and fuel stop optimization."""

    def __init__(
        self,
        geocoder: NominatimGeocoder | None = None,
        routing_provider: OSRMRouteProvider | None = None,
        station_repository: FuelStationRepository | None = None,
        optimizer: FuelOptimizer | None = None,
    ) -> None:
        self.geocoder = geocoder or NominatimGeocoder()
        self.routing_provider = routing_provider or OSRMRouteProvider()
        self.station_repository = station_repository or FuelStationRepository()
        self.optimizer = optimizer or FuelOptimizer()

    def plan_route(self, start: str, destination: str) -> dict[str, Any]:
        """Plan the route and return a JSON-ready payload."""

        cache_key = self._build_cache_key(start, destination)
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            stations = self.station_repository.load_all(allowed_country_codes=("US",))
            start_location = self.geocoder.geocode(start, countrycodes="us")
            destination_location = self.geocoder.geocode(destination, countrycodes="us")
            route = self.routing_provider.get_route(start_location, destination_location)
            stops = self.optimizer.build_plan(route.points, route.distance_miles, stations)
        except OperationalError as exc:
            raise RouteDataNotReadyError(
                "Fuel station data is not ready yet. Run migrations and import the CSV before calling this endpoint."
            ) from exc
        except (LocationNotFoundError, GeocodingError) as exc:
            raise RouteGeocodingError(str(exc)) from exc
        except (RouteNotFoundError, RoutingServiceError) as exc:
            raise RouteRoutingError(str(exc)) from exc
        except FuelPlanningError as exc:
            raise RoutePlanningServiceError(str(exc)) from exc

        plan = RoutePlan(
            distance_miles=route.distance_miles,
            fuel_needed_gallons=route.distance_miles / self.optimizer.miles_per_gallon,
            total_fuel_cost=sum(stop.cost for stop in stops),
            fuel_stops=stops,
            route_geometry=route.geometry,
        )
        response = plan.as_response()
        cache.set(cache_key, response, timeout=settings.ROUTING_CACHE_TIMEOUT_SECONDS)
        return response

    def _build_cache_key(self, start: str, destination: str) -> str:
        version = self.station_repository.current_version()
        normalized = "|".join(
            (
                normalize_text(start),
                normalize_text(destination),
                str(round(self.optimizer.max_range_miles, 3)),
                str(round(self.optimizer.miles_per_gallon, 3)),
                str(round(self.optimizer.search_radius_miles, 3)),
                str(version),
            )
        )
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        return f"route-plan:{digest}"
