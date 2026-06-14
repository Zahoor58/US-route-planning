"""Admin registration for routing models."""

from __future__ import annotations

from django.contrib import admin

from .models import FuelStation


@admin.register(FuelStation)
class FuelStationAdmin(admin.ModelAdmin):
    list_display = (
        "station_name",
        "city",
        "state",
        "country_code",
        "retail_price",
        "latitude",
        "longitude",
    )
    list_filter = ("state", "country_code")
    search_fields = ("station_name", "address", "city", "state")
    ordering = ("state", "city", "retail_price")

