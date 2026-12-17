# Soraq

Natural-language search for nearby places in Baku. Work in progress.

Type a request in Azerbaijani, Russian, English or a mix of them, and get matching places sorted by
distance. An LLM turns the request into structured filters. If it fails, a rule-based parser takes over.

- [Data report](docs/data-report-01.md): what OpenStreetMap knows about Baku
- [Parser evaluation](docs/parser-eval-02.md): how well the LLM and the rules understand 49 test queries, plus 10 holdout queries from a real user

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

**4. Connect an LLM** (optional)

Search works without an LLM, using only the rules. To use one, fill in these lines in `.env`. Any API that
is compatible with OpenAI's chat completions works.

| Setting | Meaning |
|---|---|
| `LLM_BASE_URL` | For example `https://api.openai.com/v1` or `https://openrouter.ai/api/v1` |
| `LLM_API_KEY` | Your key. Leave it blank to use only the rules |
| `LLM_MODEL` | For example `gpt-5.4-nano` |
| `LLM_JSON_MODE` | `schema`, or `object` for models that only know plain JSON mode |
| `LLM_REASONING_EFFORT` | `none` turns thinking off and keeps search fast. Leave it blank if the model rejects it |
| `LLM_TEMPERATURE` | `0` gives the most stable answers. Leave it blank if the model rejects it |

The text of each search is sent to that provider. The coordinates are not.

## Run the API

```
uvicorn app.main:app --reload
```

Interactive docs: http://localhost:8000/docs

| Endpoint | Returns |
|---|---|
| `GET /health` | Service status |
| `POST /api/search` | Places for a request in everyday language |
| `GET /api/categories` | All categories with their number of places |
| `GET /api/places/nearby` | Places around a point, closest first |
| `GET /api/places/{id}` | One place |

### Search

```bash
curl -X POST localhost:8000/api/search -H "Content-Type: application/json" --data-binary @- <<'JSON'
{"query": "yaxında çayxana", "lat": 40.3710, "lng": 49.8366}
JSON
```

This form also works in Git Bash on Windows, where letters such as "ı" break if they are part of the command
line. In PowerShell, use the form at http://localhost:8000/docs instead.

`query` can have up to 300 characters. `limit` is optional (default 20, max 100). The answer contains:

| Field | Meaning |
|---|---|
| `filters` | What the parser understood |
| `parser` | Who understood it: `llm`, `fallback` (the rules) or `cache` |
| `applied` | The filters used for this search: categories, radius (1000 m unless the request says otherwise) and name |
| `not_applied` | Understood but not used yet: `open_now`, `attributes` |
| `results` | Places, closest first, in the same form as in `/api/places/nearby` |
| `message` | Set when the request is not a search for a place. `results` is empty then |

### Places near a point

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
ruff check . ../eval
ruff format --check . ../eval
```

The tests never call a real LLM.

## Parser evaluation

Run from the repo root, with the virtual environment active:

```
python -m eval.run_parser_eval --parser fallback
python -m eval.run_parser_eval
```

The second command asks the LLM from `.env` about each query in `eval/parser_cases.jsonl`. Both save their
answers in `eval/results/` and rebuild `docs/parser-eval-02.md` from all saved runs. A run stops after 200 API
calls, retries included.

| Option | Effect |
|---|---|
| `--model NAME` | Use another model than `LLM_MODEL` |
| `--env-file PATH` | Read more settings from this file, for example to try another provider |
| `--delay SECONDS` | Pause between queries, for models with a rate limit |
| `--resume` | Keep the saved answers and ask only for the missing ones |

Notes shown in the report are in `eval/notes.md`.

## Data

Place data © OpenStreetMap contributors, available under the
[Open Database License](https://www.openstreetmap.org/copyright).
