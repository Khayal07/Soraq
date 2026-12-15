# Soraq

Natural-language search for nearby places in Baku. Work in progress.

Available so far: an import of places from OpenStreetMap into PostGIS, and an API that returns places
near a point. See the [data report](docs/data-report-01.md) for what OpenStreetMap knows about Baku.

## Setup

You need Git, Docker and Python 3.12.

```
git clone https://github.com/Khayal07/Soraq.git
cd Soraq
```

**1. Create the settings file and start the database** (from the repo root)

macOS / Linux:
```bash
cp .env.example .env
docker compose up -d --wait
```

Windows PowerShell:
```powershell
Copy-Item .env.example .env
docker compose up -d --wait
```

The database listens on port 5434. If that port is taken, change it in `.env` in all three places:
`POSTGRES_PORT`, `DATABASE_URL` and `TEST_DATABASE_URL`.

**2. Install the backend**

macOS / Linux:
```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Windows PowerShell:
```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

In Git Bash on Windows, activate with `source .venv/Scripts/activate`. If PowerShell refuses to run
`Activate.ps1`, allow it for the current window first:
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned`

Run everything below from `backend/` with the virtual environment active.

**3. Create the tables and import the places**

```
alembic upgrade head
python -m scripts.import_osm
```

The import prints a data report. It is safe to run again: known places are updated, not duplicated.
The downloaded data is cached in `data/raw/`. The public Overpass server is often busy, so the first
download may take a few tries; the script waits and retries on its own.

The import never deletes rows. Places that were removed from OpenStreetMap, or that came from an earlier
`--area bbox` run, stay in the table.

| Option | Effect |
|---|---|
| `--refresh` | Download again instead of using the cache |
| `--area bbox` | Use an approximate rectangle instead of the 12 raions of Baku |
| `--report PATH` | Also save the report to a file, replacing it. `docs/data-report-01.md` has hand-written notes, so use another path |

## Run the API

```
uvicorn app.main:app --reload
```

Interactive docs: http://localhost:8000/docs

| Endpoint | Returns |
|---|---|
| `GET /health` | Service status |
| `GET /api/categories` | All categories with their number of places |
| `GET /api/places/nearby` | Places around a point, closest first |
| `GET /api/places/{id}` | One place |

`/api/places/nearby` takes `lat` and `lng` (required), `radius_m` (default 1000, max 10000),
`category`, and `limit` (default 20, max 100). In Windows PowerShell, use `curl.exe`:

```
curl "localhost:8000/api/places/nearby?lat=40.3710&lng=49.8366&radius_m=1000"
curl "localhost:8000/api/places/nearby?lat=40.3710&lng=49.8366&category=chayxana&limit=5"
```

## Tests and linting

The database must be running. Tests use their own database, `soraq_test`, which they create themselves.

```
pytest
ruff check .
ruff format --check .
```

## Data

Place data © OpenStreetMap contributors, available under the
[Open Database License](https://www.openstreetmap.org/copyright).
