"""Geocoding helpers for route endpoints and station city centroids."""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import asdict, dataclass
from math import cos, radians
from typing import Any

import requests
from django.conf import settings
from django.core.cache import cache

from .geometry import GeoPoint

try:  # pragma: no cover - dependency availability is environment-specific.
    import geonamescache
except ImportError:  # pragma: no cover
    geonamescache = None


LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResolvedLocation:
    """Resolved geographic location."""

    query: str
    display_name: str
    latitude: float
    longitude: float
    source: str
    country_code: str | None = None

    def as_point(self) -> GeoPoint:
        return GeoPoint(self.latitude, self.longitude)


class GeocodingError(Exception):
    """Base class for geocoding failures."""


class LocationNotFoundError(GeocodingError):
    """Raised when a location cannot be resolved."""


def normalize_text(value: str) -> str:
    """Normalize a piece of text for cache keys and comparisons."""

    cleaned = re.sub(r"[^\w\s]", " ", value or "")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip().casefold()


def split_location_query(query: str) -> tuple[str | None, str | None, str | None]:
    """Split a free-form location string into city, state and country hints."""

    parts = [part.strip() for part in query.split(",") if part.strip()]
    if len(parts) < 2:
        return None, None, None
    city = parts[0]
    state = parts[1]
    country = ", ".join(parts[2:]).strip() if len(parts) > 2 else "USA"
    return city, state, country


class NominatimGeocoder:
    """Thin wrapper around the public Nominatim search API."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.base_url = (base_url or settings.NOMINATIM_BASE_URL).rstrip("/")
        self.timeout_seconds = timeout_seconds or settings.ROUTING_REQUEST_TIMEOUT_SECONDS
        self.session = session or requests.Session()

    def geocode(self, query: str, countrycodes: str | None = None) -> ResolvedLocation:
        """Resolve a route endpoint into latitude/longitude."""

        cache_key = f"geocode:nominatim:{normalize_text(query)}:{countrycodes or 'any'}"
        cached = cache.get(cache_key)
        if cached is not None:
            return ResolvedLocation(**cached)

        try:
            response = self.session.get(
                f"{self.base_url}/search",
                params=self._build_params(query, countrycodes=countrycodes),
                headers=self._headers(),
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:  # pragma: no cover - network failures are mocked in tests.
            raise GeocodingError(f"Nominatim request failed for '{query}': {exc}") from exc
        except ValueError as exc:  # pragma: no cover - invalid JSON is rare.
            raise GeocodingError(f"Nominatim returned invalid JSON for '{query}'.") from exc

        if not payload:
            raise LocationNotFoundError(f"Could not geocode location: {query}")

        item = payload[0]
        location = ResolvedLocation(
            query=query,
            display_name=item.get("display_name", query),
            latitude=float(item["lat"]),
            longitude=float(item["lon"]),
            source="nominatim",
            country_code=self._extract_country_code(item),
        )
        cache.set(cache_key, asdict(location), timeout=settings.GEOCODING_CACHE_TIMEOUT_SECONDS)
        return location

    def _build_params(self, query: str, countrycodes: str | None = None) -> dict[str, str]:
        city, state, country = split_location_query(query)
        params = {
            "format": "jsonv2",
            "limit": "1",
            "addressdetails": "1",
        }
        if city and state:
            params["city"] = city
            params["state"] = state
            params["country"] = country or "USA"
        else:
            params["q"] = query
        if countrycodes:
            params["countrycodes"] = countrycodes
        return params

    def _headers(self) -> dict[str, str]:
        return {
            "User-Agent": settings.NOMINATIM_USER_AGENT,
            "Accept": "application/json",
        }

    @staticmethod
    def _extract_country_code(payload: dict[str, Any]) -> str | None:
        address = payload.get("address")
        if isinstance(address, dict):
            country_code = address.get("country_code")
            if isinstance(country_code, str) and country_code.strip():
                return country_code.strip().upper()
        return None


class StationLocationResolver:
    """Resolve station city/state pairs to approximate coordinates."""

    def __init__(self, fallback_geocoder: NominatimGeocoder | None = None) -> None:
        self.fallback_geocoder = fallback_geocoder or NominatimGeocoder()
        self._station_cache: dict[tuple[str, str, str, str], ResolvedLocation] = {}
        self._city_cache: dict[tuple[str, str], ResolvedLocation] = {}
        self._geonames = self._build_geonames_index()
        self._city_index = self._build_city_index()

    def resolve(
        self,
        station_name: str,
        address: str,
        city: str,
        state: str,
    ) -> ResolvedLocation:
        """Resolve a fuel station to a point on the map."""

        cache_key = tuple(
            normalize_text(value)
            for value in (station_name, address, city, state)
        )
        cached = self._station_cache.get(cache_key)
        if cached is not None:
            return cached

        base_location = self._resolve_city_center(city, state)
        latitude, longitude = self._apply_jitter(
            base_location.latitude,
            base_location.longitude,
            station_name,
            address,
            city,
            state,
        )
        resolved = ResolvedLocation(
            query=f"{city}, {state}",
            display_name=f"{city}, {state}",
            latitude=latitude,
            longitude=longitude,
            source=base_location.source,
            country_code=base_location.country_code,
        )
        self._station_cache[cache_key] = resolved
        return resolved

    def _resolve_city_center(self, city: str, state: str) -> ResolvedLocation:
        cache_key = (normalize_text(city), normalize_text(state))
        cached = self._city_cache.get(cache_key)
        if cached is not None:
            return cached

        if self._geonames is not None:
            resolved = self._resolve_with_geonames(city, state)
            if resolved is not None:
                self._city_cache[cache_key] = resolved
                return resolved

        resolved = self._resolve_with_nominatim(city, state)
        self._city_cache[cache_key] = resolved
        return resolved

    def _resolve_with_geonames(
        self,
        city: str,
        state: str,
    ) -> ResolvedLocation | None:
        if not self._city_index:
            return None

        normalized_city = normalize_text(city)
        candidates = list(self._city_index.get(normalized_city, []))
        if not candidates:
            candidates = self._search_city_candidates(city)
        if not candidates:
            return None

        filtered = [candidate for candidate in candidates if self._state_matches(candidate, state)]
        if filtered:
            candidates = filtered

        candidate = max(
            candidates,
            key=lambda item: (
                1 if normalize_text(str(item.get("name", ""))) == normalized_city else 0,
                int(item.get("population") or 0),
            ),
        )
        return ResolvedLocation(
            query=f"{city}, {state}",
            display_name=f"{city}, {state}",
            latitude=float(candidate["latitude"]),
            longitude=float(candidate["longitude"]),
            source="geonamescache",
            country_code=str(candidate.get("countrycode", "")).upper() or None,
        )

    def _resolve_with_nominatim(self, city: str, state: str) -> ResolvedLocation:
        query = ", ".join(part for part in (city, state) if part)
        return self.fallback_geocoder.geocode(query)

    def _build_geonames_index(self):
        if geonamescache is None:  # pragma: no cover - exercised in environments without package.
            LOGGER.warning("geonamescache is not installed; station coordinates will use Nominatim.")
            return None

        return geonamescache.GeonamesCache(min_city_population=500)

    def _build_city_index(self) -> dict[str, list[dict[str, Any]]]:
        if self._geonames is None:
            return {}

        cities = self._geonames.get_cities()
        index: dict[str, list[dict[str, Any]]] = {}
        for city in cities.values():
            normalized = normalize_text(str(city.get("name", "")))
            index.setdefault(normalized, []).append(city)
        return index

    def _search_city_candidates(self, city: str) -> list[dict[str, Any]]:
        if self._geonames is None:
            return []
        results = self._geonames.search_cities(city, case_sensitive=False, contains_search=True)
        if isinstance(results, dict):
            return list(results.values())
        return list(results)

    def _state_matches(self, candidate: dict[str, Any], state: str) -> bool:
        if not state:
            return True
        normalized_state = normalize_text(state)
        candidate_values = {
            normalize_text(str(candidate.get("admin1code", ""))),
            normalize_text(str(candidate.get("admin1", ""))),
            normalize_text(str(candidate.get("state", ""))),
            normalize_text(str(candidate.get("state_code", ""))),
            normalize_text(str(candidate.get("region", ""))),
        }
        return normalized_state in candidate_values

    def _apply_jitter(
        self,
        latitude: float,
        longitude: float,
        station_name: str,
        address: str,
        city: str,
        state: str,
    ) -> tuple[float, float]:
        """Spread stations within a city slightly so they do not overlap exactly."""

        seed = hashlib.sha1(
            "|".join((station_name, address, city, state)).encode("utf-8")
        ).digest()
        lat_fraction = int.from_bytes(seed[:4], "big") / 2**32
        lon_fraction = int.from_bytes(seed[4:8], "big") / 2**32
        lat_offset = (lat_fraction - 0.5) * 0.03
        lon_offset = (lon_fraction - 0.5) * 0.03
        lon_scale = max(cos(radians(latitude)), 0.35)
        return latitude + lat_offset, longitude + (lon_offset / lon_scale)
