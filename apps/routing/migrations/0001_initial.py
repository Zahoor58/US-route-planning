"""Initial schema for routing models."""

from __future__ import annotations

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies: list[tuple[str, str]] = []

    operations = [
        migrations.CreateModel(
            name="FuelStation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source_id", models.CharField(blank=True, db_index=True, default="", max_length=64)),
                ("station_name", models.CharField(max_length=255)),
                ("address", models.CharField(max_length=255)),
                ("city", models.CharField(db_index=True, max_length=128)),
                ("state", models.CharField(db_index=True, max_length=32)),
                ("country_code", models.CharField(db_index=True, default="US", max_length=2)),
                ("latitude", models.FloatField(db_index=True)),
                ("longitude", models.FloatField(db_index=True)),
                ("retail_price", models.DecimalField(decimal_places=4, db_index=True, max_digits=8)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["state", "city", "retail_price", "station_name"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=["source_id", "station_name", "address", "city", "state", "country_code"],
                        name="unique_fuel_station_identity",
                    )
                ],
                "indexes": [
                    models.Index(fields=["latitude"], name="fuel_station_lat_idx"),
                    models.Index(fields=["longitude"], name="fuel_station_lon_idx"),
                    models.Index(fields=["state"], name="fuel_station_state_idx"),
                    models.Index(fields=["retail_price"], name="fuel_station_price_idx"),
                    models.Index(fields=["state", "retail_price"], name="fuel_state_price_idx"),
                    models.Index(fields=["latitude", "longitude"], name="fuel_lat_lon_idx"),
                ],
            },
        ),
    ]

