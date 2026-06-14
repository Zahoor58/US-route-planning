"""Repositories for retrieving fuel stations efficiently."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from django.conf import settings
from django.core.cache import cache

from apps.routing.models import FuelStation


VERSION_CACHE_KEY = "fuel-station-snapshots-version"


@dataclass(frozen=True)
class FuelStationSnapshot:
    """Lightweight station snapshot used during route optimization."""

    id: int
    source_id: str
    station_name: str
    address: str
    city: str
    state: str
    country_code: str
    latitude: float
    longitude: float
    retail_price: float

    def as_point(self):  # pragma: no cover - convenience wrapper
        from .geometry import GeoPoint

        return GeoPoint(self.latitude, self.longitude)


class FuelStationRepository:
    """Load fuel stations from the database once and reuse them from cache."""

    def current_version(self) -> int:
        version = cache.get(VERSION_CACHE_KEY)
        if version is None:
            version = 1
            cache.set(VERSION_CACHE_KEY, version, timeout=None)
        return int(version)

    def bump_version(self) -> int:
        new_version = self.current_version() + 1
        cache.set(VERSION_CACHE_KEY, new_version, timeout=None)
        return new_version

    def invalidate_cache(self) -> None:
        """Invalidate cached station snapshots after an import."""

        previous_version = self.current_version()
        cache.delete(self._snapshot_cache_key(previous_version, None))
        cache.delete(self._snapshot_cache_key(previous_version, ("US",)))
        self.bump_version()

    def load_all(self, allowed_country_codes: Sequence[str] | None = ("US",)) -> list[FuelStationSnapshot]:
        """Load all stations from the database and cache the light-weight snapshots."""

        normalized_countries = tuple(sorted(code.upper() for code in allowed_country_codes)) if allowed_country_codes else None
        cache_key = self._snapshot_cache_key(self.current_version(), normalized_countries)
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        queryset = FuelStation.objects.all().only(
            "id",
            "source_id",
            "station_name",
            "address",
            "city",
            "state",
            "country_code",
            "latitude",
            "longitude",
            "retail_price",
        )
        snapshots = [
            FuelStationSnapshot(
                id=station.id,
                source_id=station.source_id,
                station_name=station.station_name,
                address=station.address,
                city=station.city,
                state=station.state,
                country_code=station.country_code.upper(),
                latitude=float(station.latitude),
                longitude=float(station.longitude),
                retail_price=float(station.retail_price),
            )
            for station in queryset.iterator(chunk_size=1000)
            if normalized_countries is None or station.country_code.upper() in normalized_countries
        ]
        cache.set(cache_key, snapshots, timeout=settings.ROUTING_CACHE_TIMEOUT_SECONDS)
        return snapshots

    def _snapshot_cache_key(
        self,
        version: int,
        allowed_country_codes: Sequence[str] | None,
    ) -> str:
        filter_part = "all" if allowed_country_codes is None else "-".join(allowed_country_codes)
        return f"fuel-station-snapshots:{version}:{filter_part}"
