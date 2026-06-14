"""Tests for the CSV import management command."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.routing.models import FuelStation
from apps.routing.services.geocoding import ResolvedLocation


CSV_CONTENT = """OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price
1,Alpha Fuel,100 Main St,Dallas,TX,1,3.50
1,Alpha Fuel,100 Main St,Dallas,TX,1,3.45
2,Beta Fuel,200 Main St,Phoenix,AZ,1,3.75
"""


@pytest.mark.django_db
def test_import_fuel_prices_loads_unique_stations(tmp_path: Path) -> None:
    csv_path = tmp_path / "fuel-prices.csv"
    csv_path.write_text(CSV_CONTENT, encoding="utf-8")

    def fake_resolve(station_name: str, address: str, city: str, state: str) -> ResolvedLocation:
        coordinates = {
            "Dallas": (32.7767, -96.7970),
            "Phoenix": (33.4484, -112.0740),
        }
        latitude, longitude = coordinates[city]
        return ResolvedLocation(
            query=f"{city}, {state}",
            display_name=f"{city}, {state}",
            latitude=latitude,
            longitude=longitude,
            source="test",
            country_code="US",
        )

    with patch(
        "apps.routing.management.commands.import_fuel_prices.StationLocationResolver.resolve",
        side_effect=fake_resolve,
    ):
        call_command("import_fuel_prices", str(csv_path))

    assert FuelStation.objects.count() == 2
    alpha = FuelStation.objects.get(station_name="Alpha Fuel")
    beta = FuelStation.objects.get(station_name="Beta Fuel")
    assert alpha.retail_price == Decimal("3.4500")
    assert beta.retail_price == Decimal("3.7500")
    assert alpha.country_code == "US"

