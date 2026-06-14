"""Import fuel prices from the provided CSV into the database."""

from __future__ import annotations

import csv
import re
from collections import OrderedDict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.routing.models import FuelStation
from apps.routing.services.geocoding import GeocodingError, StationLocationResolver
from apps.routing.services.repositories import FuelStationRepository


def _normalize(value: str | None) -> str:
    cleaned = re.sub(r"\s+", " ", value or "")
    return cleaned.strip()


@dataclass(frozen=True)
class StationRow:
    source_id: str
    station_name: str
    address: str
    city: str
    state: str
    retail_price: Decimal

    @property
    def identity_key(self) -> tuple[str, str, str, str, str]:
        return (
            self.source_id.casefold(),
            self.station_name.casefold(),
            self.address.casefold(),
            self.city.casefold(),
            self.state.casefold(),
        )


class Command(BaseCommand):
    help = "Import fuel station prices from the supplied CSV file."

    def add_arguments(self, parser) -> None:  # noqa: D401, ANN001
        parser.add_argument("csv_path", type=str, help="Path to the fuel prices CSV file.")

    def handle(self, *args, **options):  # noqa: D401, ANN002, ANN003
        csv_path_value = options.get("csv_path") or (args[0] if args else None)
        if not csv_path_value:
            raise CommandError("Usage: python manage.py import_fuel_prices <csv_path>")

        csv_path = Path(csv_path_value).expanduser().resolve()
        if not csv_path.exists():
            raise CommandError(f"CSV file does not exist: {csv_path}")

        total_rows, unique_rows, skipped_rows, stations = self._load_rows(csv_path)
        if not stations:
            raise CommandError("No stations could be imported from the provided CSV file.")

        resolver = StationLocationResolver()
        records: list[FuelStation] = []
        for row in stations:
            try:
                location = resolver.resolve(row.station_name, row.address, row.city, row.state)
            except GeocodingError as exc:
                skipped_rows += 1
                self.stderr.write(self.style.WARNING(f"Skipping {row.station_name} ({row.city}, {row.state}): {exc}"))
                continue

            records.append(
                FuelStation(
                    source_id=row.source_id,
                    station_name=row.station_name,
                    address=row.address,
                    city=row.city,
                    state=row.state,
                    country_code=(location.country_code or "US").upper(),
                    latitude=location.latitude,
                    longitude=location.longitude,
                    retail_price=row.retail_price,
                )
            )

        if not records:
            raise CommandError("No stations could be geocoded from the provided CSV file.")

        with transaction.atomic():
            FuelStation.objects.all().delete()
            FuelStation.objects.bulk_create(records, batch_size=1000)

        FuelStationRepository().invalidate_cache()

        self.stdout.write(
            self.style.SUCCESS(
                "Imported "
                f"{len(records)} stations from {total_rows} CSV rows "
                f"({unique_rows} unique station keys, {skipped_rows} skipped)."
            )
        )

    def _load_rows(self, csv_path: Path) -> tuple[int, int, int, list[StationRow]]:
        unique_rows: OrderedDict[tuple[str, str, str, str, str], StationRow] = OrderedDict()
        total_rows = 0
        skipped_rows = 0

        with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            required_headers = {
                "OPIS Truckstop ID",
                "Truckstop Name",
                "Address",
                "City",
                "State",
                "Retail Price",
            }
            missing_headers = required_headers - set(reader.fieldnames or [])
            if missing_headers:
                raise CommandError(f"CSV file is missing required columns: {sorted(missing_headers)}")

            for row in reader:
                total_rows += 1
                try:
                    station_row = StationRow(
                        source_id=_normalize(row.get("OPIS Truckstop ID")),
                        station_name=_normalize(row.get("Truckstop Name")),
                        address=_normalize(row.get("Address")),
                        city=_normalize(row.get("City")),
                        state=_normalize(row.get("State")),
                        retail_price=Decimal(_normalize(row.get("Retail Price"))),
                    )
                except (InvalidOperation, AttributeError) as exc:
                    skipped_rows += 1
                    self.stderr.write(
                        self.style.WARNING(f"Skipping row {total_rows} because it could not be parsed: {exc}")
                    )
                    continue

                existing = unique_rows.get(station_row.identity_key)
                if existing is None or station_row.retail_price < existing.retail_price:
                    unique_rows[station_row.identity_key] = station_row

        return total_rows, len(unique_rows), skipped_rows, list(unique_rows.values())
