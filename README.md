# US-route-planning

Production-style Django 6 API for planning a US road trip, identifying the cheapest fuel stops
near the route, and estimating trip fuel cost.

## What it does

- Accepts a `start` and `destination` in the USA
- Calls OSRM once to fetch route geometry and route distance
- Uses Nominatim for start and destination geocoding
- Uses the provided CSV to load fuel station prices into the database
- Picks the cheapest reachable station near each 500-mile checkpoint
- Returns route geometry, fuel stops, gallons purchased, and total fuel spend

## Tech Stack

- Python 3.13
- Django 6.0.6
- Django REST Framework
- drf-spectacular for OpenAPI/Swagger
- SQLite by default for the assessment
- OSRM public routing API
- Nominatim search API
- geonamescache for offline station city centroids, with Nominatim fallback

## Project Layout

```text
apps/
  routing/
    api/
    management/
    services/
    models.py
config/
tests/
```

## Setup

```bash
git clone <repo>
cd Backend-Django-Engineer
cp .env.example .env
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
```

## Import Fuel Data

```bash
python manage.py import_fuel_prices /path/to/fuel-prices-for-be-assessment.csv
```

Notes:

- The import command keeps the lowest price for duplicate station rows.
- It replaces the current fuel station table with the CSV contents.
- If you are running inside Docker, copy the CSV into the project directory first or mount the directory that contains it, then pass the in-container path such as `/app/fuel-prices-for-be-assessment.csv`.

## Run the API

```bash
python manage.py runserver
```

## Docker

```bash
docker compose up --build
```

Docker steps:

1. Start the app:
   ```bash
   docker compose up --build
   ```
2. Import the fuel data into the container:
   ```bash
   docker compose exec web python manage.py import_fuel_prices /app/fuel-prices-for-be-assessment.csv
   ```
3. Test the API in a browser or Postman:
   - `http://localhost:8000/api/docs/`
   - `http://localhost:8000/api/schema/`
   - `POST http://localhost:8000/api/v1/route/`

The API will be available on `http://localhost:8000`.
The container uses Django's built-in defaults, so you can run it without creating a `.env` file.
If you want to override settings, copy `.env.example` to `.env` and add your values there before starting Docker.

Troubleshooting:
- If you see `no such table: routing_fuelstation`, run `docker compose exec web python manage.py migrate --noinput` and then import the CSV again with `docker compose exec web python manage.py import_fuel_prices /app/fuel-prices-for-be-assessment.csv`.

## Example Request

```bash
curl -X POST http://localhost:8000/api/v1/route/ \
  -H "Content-Type: application/json" \
  -d '{
    "start": "Dallas, TX",
    "destination": "Phoenix, AZ"
  }'
```

Example response shape:

```json
{
  "distance_miles": 1542.8,
  "fuel_needed_gallons": 154.28,
  "total_fuel_cost": 528.19,
  "fuel_stops": [
    {
      "stop_number": 1,
      "station_name": "ABC Fuel",
      "city": "Amarillo",
      "state": "TX",
      "price_per_gallon": 3.21,
      "gallons": 50,
      "cost": 160.5,
      "latitude": 35.2,
      "longitude": -101.8
    }
  ],
  "route": {
    "geometry": "<encoded_polyline>"
  }
}
```

## API Docs

- Swagger/OpenAPI: `http://localhost:8000/api/docs/`
- Schema: `http://localhost:8000/api/schema/`

## Tests

```bash
pytest
```

## How It Works

1. Geocode the start and destination with Nominatim.
2. Fetch one driving route from OSRM.
3. Decode the polyline geometry into points.
4. Build checkpoints every 500 miles.
5. Load fuel stations once from the database and cache them.
6. Choose the cheapest station near each checkpoint.
7. Calculate gallons and cost per segment.

## Environment Variables

See `.env.example` for the full list.

## External Sources

- Django download page: https://www.djangoproject.com/download/
- OSRM route API docs: https://project-osrm.org/docs/v5.24.0/api/
- Nominatim search API docs: https://nominatim.org/release-docs/latest/api/Search/
- geonamescache package: https://pypi.org/project/geonamescache/
