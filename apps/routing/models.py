"""Database models for the fuel route planner."""

from __future__ import annotations

from decimal import Decimal

from django.db import models


class FuelStation(models.Model):
    """Fuel station price record imported from the assessment CSV."""

    source_id = models.CharField(max_length=64, blank=True, default="", db_index=True)
    station_name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=128, db_index=True)
    state = models.CharField(max_length=32, db_index=True)
    country_code = models.CharField(max_length=2, default="US", db_index=True)
    latitude = models.FloatField(db_index=True)
    longitude = models.FloatField(db_index=True)
    retail_price = models.DecimalField(max_digits=8, decimal_places=4, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["state", "city", "retail_price", "station_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["source_id", "station_name", "address", "city", "state", "country_code"],
                name="unique_fuel_station_identity",
            )
        ]
        indexes = [
            models.Index(fields=["latitude"], name="fuel_station_lat_idx"),
            models.Index(fields=["longitude"], name="fuel_station_lon_idx"),
            models.Index(fields=["state"], name="fuel_station_state_idx"),
            models.Index(fields=["retail_price"], name="fuel_station_price_idx"),
            models.Index(fields=["state", "retail_price"], name="fuel_state_price_idx"),
            models.Index(fields=["latitude", "longitude"], name="fuel_lat_lon_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.station_name} - {self.city}, {self.state}"

    @property
    def price_as_decimal(self) -> Decimal:
        return Decimal(self.retail_price)

