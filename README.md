# Soraq

Natural-language search for nearby places in Baku. Work in progress.

Type a request in Azerbaijani, Russian, English or a mix of them, and get matching places, ranked by how well
they match and how close they are. An LLM turns the request into structured filters. If it fails, a rule-based
parser takes over.

![Search for open bars on a desktop screen: the list on the left, the map with tea glass markers on the right](docs/screenshots/open-bar-desktop-dark.png)

More [screenshots](docs/screenshots/): phone and desktop, light and dark.

- [Data report](docs/data-report-01.md): what OpenStreetMap knows about Baku
- [Attribute report](docs/data-report-03.md): which places are known to have Wi-Fi, outdoor seating, desserts or
  late hours, and how many opening hours can be read
- [Hookah report](docs/data-report-04.md): which places offer hookah according to the web, and what waits for review
- [Report on both sources](docs/data-report-06.md): what Overture Maps adds, and how many places are confirmed.
  The [check before the import](docs/overture-check.md) explains why its places count as unconfirmed
- [Parser evaluation](docs/parser-eval-02.md): how well the LLM and the rules understand 75 test queries, plus 10
  holdout queries from a real user

## Setup

You need Git, Docker and Python 3.12, and Node.js 22 or 24 for the web app.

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

If you keep two copies of the repo, give the second one its own port and start its database with
`docker compose -p soraq-second up -d --wait`. Some terminals turn the `.env` of an opened folder into environment
variables (VS Code does with `python.terminal.useEnvFile`), and those win over the `.env` of the other copy. The
backend therefore stops with an error if `DATABASE_URL`, `TEST_DATABASE_URL` or `LLM_API_KEY` differ between the two.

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
python -m scripts.import_overture
python -m scripts.import_enrichment
python -m scripts.import_checks
```

| Script | What it does |
|---|---|
| `import_osm` | Places from OpenStreetMap |
| `import_overture` | Places that OpenStreetMap lacks, from [Overture Maps](https://overturemaps.org), see [Two sources](#two-sources) |
| `import_enrichment` | Facts about hookah, see [Enrichment](#enrichment) |
| `import_checks` | Places that a person has checked, see [Hand checks](#hand-checks) |

All of them are safe to run again: known places are updated, not duplicated, and none of them undoes the work of
another. The first two print a data report. Downloads are cached in `data/raw/`. The public Overpass server is
often busy, so the first download may take a few tries; the script waits and retries on its own.

The OpenStreetMap import never deletes rows. Places that were removed from OpenStreetMap, or that came from an earlier
`--area bbox` run, stay in the table.

After pulling new changes, run all commands again: a new migration may add columns, and the imports fill them.

| Option of `import_osm` | Effect |
|---|---|
| `--refresh` | Download again instead of using the cache |
| `--area bbox` | Use an approximate rectangle instead of the 12 raions of Baku |
| `--report PATH` | Also save the report to a file, replacing it. `docs/data-report-01.md` has hand-written notes, so use another path |
| `--attribute-report PATH` | Save the attribute report to a file, replacing it. `docs/data-report-03.md` has hand-written notes too |

| Option of `import_overture` | Effect |
|---|---|
| `--release NAME` | Use this release, for example `2026-12-16.0`, instead of the newest. Overture keeps only the last two online |
| `--report PATH` | Also save the report to a file, replacing it. `docs/data-report-06.md` has hand-written notes, so use another path |
| `--force` | Go on even if more than half of the Overture places would be removed. Without it the import stops, because that is usually a broken download |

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
| `filters` | What the parser understood. If it finds nothing to search for in "where is X" but X is the whole name of a place in the database (words such as "kafe" don't count), this is a search for that name instead |
| `parser` | Who understood it: `llm`, `fallback` (the rules) or `cache` |
| `not_searched` | Why no search was made: `unsupported` (not about places to eat, drink or smoke) or `not_understood` (the rules found no category, name, attribute, distance or "open now", and no place has the name that was asked for). `null` if a search was made |
| `applied` | The filters used: `categories`, `radius_m` (the radius actually used, `null` if all of Baku was searched), `radius_expanded`, `whole_city` (`true` if all of Baku was searched), `name_query`, `open_now`, and the `attributes` used for ranking. A search for a name uses no category, so a wrong category can never hide the place that was named |
| `not_applied` | Attributes that were asked for but have no data yet, each with the reason `"no data yet"`. They never remove a place |
| `results` | Places, best match first, with the fields of `/api/places/nearby` plus `open_status`, `attributes` (known values only), `score`, `match_reasons`, `sources` (for facts from the web: `attribute`, `source_url`, `confidence`), `source` (`osm` or `overture`), and `confirmed`, `confirmed_at` and `confirmed_by`, see [Confirmed places](#confirmed-places) |
| `message` | Set when no search was made. `results` is empty and `applied` is `null` then |

### How results are ranked

Every place within the radius gets a score, the sum of these points:

- **Distance:** up to 1 point. A place at the search point gets 1, a place at the edge of the radius gets 0.
  When all of Baku was searched, distance gives no points.
- **Unconfirmed places** count as 300 m further away than they are, but never as more than 30% of the radius. That is
  0.3 points at 1 km and 0.1 points at 3 km. So a confirmed place up to 300 m further away comes first, and one at the
  other end of the radius doesn't. 300 m is a walk of about four minutes, which seems a fair price for not standing in
  front of a closed door. In all of Baku there is no such penalty.
- **Attributes that were asked for:** Wi-Fi, outdoor seating, desserts and late night (open after midnight) come
  from OpenStreetMap tags, hookah from [Enrichment](#enrichment). A place known to have the attribute gets 2
  points, a place known not to have it loses 2, and a place nobody knows about gets nothing. Other attributes,
  such as "quiet", have no data yet and change nothing.
- **Open now, if asked for:** an open place gets 2 points, a place with unknown hours gets nothing, and closed
  places are left out.

One match is worth more than any difference in distance, also with the penalty. So a place that matches more of the request comes
first, and among places that match equally, the closer one wins. Places with the same score are ordered by
distance, then by id.

`match_reasons` lists what earned or cost points, then the distance: `["wifi", "open", "450 m"]`, or
`["no wifi", "unconfirmed", "50 m"]`.

#### Confirmed places

Places close, and open data notices it late. So each result says whether there is a sign that it still exists:

| `confirmed_by` | `confirmed` | Meaning |
|---|---|---|
| `hand_check` | `true` | A person found it open in the last 12 months |
| `osm_edit` | `true` | Somebody edited it in OpenStreetMap in the last 3 years. Weaker: the edit may be about anything |
| `null` | `false` | Neither. That includes every Overture place without a hand check |

`confirmed_at` is the date of the check or the edit. Places that a person found closed never appear, however long
ago that was.

**Hookah.** Whoever wants to smoke hookah gets hookah lounges and any other place known to offer it, whatever
its category. A hookah lounge counts as having hookah unless a stored fact says otherwise.

**Open status.** Every result has `open_status`: `open`, `closed` or `unknown`, read from the `opening_hours`
tag in Baku time. Only 16% of the OpenStreetMap places have that tag, and Overture has no hours at all. A missing or unreadable one gives `unknown`, never `closed`.

**A wider radius.** If the request names no distance and fewer than 5 places are found within 1 km, the search
tries 3 km, then 10 km. A search for a name, such as "KFC", widens only when nothing is found, and after 10 km it
looks in all of Baku. A distance given in the request is never exceeded. `applied` says what was searched:

| What was searched | `radius_m` | `radius_expanded` | `whole_city` |
|---|---|---|---|
| The first radius: 1 km, or the distance in the request | that radius | `false` | `false` |
| A wider radius | `3000` or `10000` | `true` | `false` |
| All of Baku, only for a name without a distance | `null` | `true` | `true` |

`whole_city` is also `true` when nothing was found. Then no place in the data has that name, or, if the request
says "open now", all of them are closed.

### Places near a point

`/api/places/nearby` takes `lat` and `lng` (required), `radius_m` (default 1000, max 10000),
`category`, and `limit` (default 20, max 100). In Windows PowerShell, use `curl.exe`:

```
curl "localhost:8000/api/places/nearby?lat=40.3710&lng=49.8366&radius_m=1000"
curl "localhost:8000/api/places/nearby?lat=40.3710&lng=49.8366&category=chayxana&limit=5"
```

## Run the web app

You need Node.js 22.13 or later (22 or 24) and the API running on port 8000 (above). In a second terminal, from
the repo root:

macOS / Linux:
```bash
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

Windows PowerShell:
```powershell
cd frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

Open http://localhost:3000. For the production build, use `npm run build` and `npm start` instead of
`npm run dev`.

The browser only talks to the Next.js server, which passes searches on to the API. The API's address is in
`frontend/.env.local` (`API_BASE_URL`) and never reaches the browser.

- **Search point:** Fountain Square, your own location, or any point in Baku that you tap on the map. The browser
  asks for your location when you search for the first time, never when the page opens.
- **Tea glasses:** each place is an armudu, a Baku tea glass. A full one is open, a plain tinted one has unknown
  hours, and an empty one with a saucer on top is closed. A tap on a glass that overlaps others zooms in until it
  stands free.
- **Checked or not:** a place without any recent sign of life says "Son vaxtlar yoxlanmayıb" ("Not checked
  recently"). If that is true for the whole list, the list says it once. A place that a person checked shows
  "Yoxlanılıb" and the month. A recent edit in OpenStreetMap shows neither.
- **Languages:** Azerbaijani, Russian and English. The texts are in `frontend/lib/i18n/`.
- **Themes:** light and dark, following the system.

### Map

The map is drawn by [MapLibre GL](https://maplibre.org) with tiles from [OpenFreeMap](https://openfreemap.org).
We chose it because it needs no key and its terms (read in December 2026) allow free use, also commercially.
They give no uptime guarantee, so the list works without the map, and they require the credit that is always
shown on it. The style is our own: `frontend/lib/map-style.ts`.

### Privacy

- Your coordinates go only to our own API, with each search. They are not stored, logged or put in the URL.
- Like every online map, this one asks for the tiles of the area it shows, so OpenFreeMap can tell roughly which
  part of Baku you look at.
- The directions link opens Google Maps with the place's coordinates, not yours.

### Change the API's types

`frontend/lib/api/schema.ts` is generated. After a change to the API, run `npm run api-types` while the API is
running. A new category or attribute is then a type error until it has a text in all three languages.

## Two sources

OpenStreetMap is the main source. Overture Maps adds places that it lacks, mostly from Facebook pages. The rules come
from a [check on real data](docs/overture-check.md):

- **How sure Overture must be:** 0.5 for çayxanas and hookah lounges, 0.7 for the rest. The values are in
  `MIN_CONFIDENCE` and `MIN_CONFIDENCE_BY_CATEGORY` in `backend/app/services/overture_rules.py`.
- **Left out:** places under other licences than we can follow (Foursquare), points shared by 10 or more places, second
  entries for the same place, and kinds of places that we don't cover.
- **The same place:** the same name within 300 m, a similar one within 100 m, or the same phone and a partly similar name.
  Sharing only a common word such as "old" or "dönər" isn't enough.
- **In both sources:** the OpenStreetMap place stays as it is. Only a missing phone or website is taken from Overture.
  Those are kept apart in the column `filled_contacts`, with the place they came from.
- **Doubtful pairs** are not imported. They are listed in `data/raw/overture_doubtful_<release>.csv`.
- **Gone from a newer release:** the place is removed, unless it has a hand check or a stored fact.

## Hand checks

`data/enrichment/place_checks.csv` says which places a person has seen open or closed. To add some, from `backend/`:

1. List what nobody has checked, unconfirmed places first:
   `python -m scripts.list_unchecked --lat 40.3757 --lng 49.8427 --radius-m 600 --category chayxana`.
   Leave out `--category` for all kinds. The list goes to `data/raw/unchecked.csv`, with phone, links and distance.
2. Fill in `status` (`open` or `closed`), `checked_at` (like `2026-12-22`) and, if you like, `note`. Rows without a
   status are skipped.
3. Copy the filled-in rows to `place_checks.csv`. The extra columns may stay. Keep the file as UTF-8 with commas.
4. `python -m scripts.import_checks` makes the database say the same as the file. A mistake is reported with its line,
   and then nothing changes.

The file is public, so don't write down who checked a place.

## Enrichment

OpenStreetMap knows only 9 hookah lounges in Baku. More places come from two lists that were collected by hand
from the web. Each fact is stored with a link to its source, how sure it is and when it was checked. Only the
fact itself is stored; no text is copied from the sources.

| File in `data/enrichment/` | Content |
|---|---|
| `web_hookah_venues.csv` | Venues that offer hookah according to a web page |
| `lounge_hookah_check.csv` | Places with "lounge" in their OpenStreetMap name, checked one by one |
| `hookah_matches.csv` | Which venue is which OpenStreetMap place. Written by `match_enrichment`, reviewed by hand |
| `notes.md` | Notes that are added to the report |

To update the facts, from `backend/`:

1. `python -m scripts.match_enrichment` compares names and streets, writes `hookah_matches.csv` and prints what
   needs a review. A venue is `matched` only when one place clearly fits. Reviews from before are kept.
2. Write `accept` or `reject` in the `review` column of the `ambiguous` rows. Until then they are not used.
   `reject` also works on a `matched` row. Keep the file as UTF-8 with commas.
3. `python -m scripts.import_enrichment --report ../docs/data-report-04.md` makes the database say the same as the
   files and rebuilds the report. Running it twice changes nothing.

The facts have their own table, `place_facts`, so the imports of places don't touch them.

## Tests and linting

The database must be running. Tests use their own database, `soraq_test`, which they create themselves.

```
pytest
ruff check . ../eval
ruff format --check . ../eval
```

The tests never call a real LLM.

The web app has its own, in `frontend/`:

```
npx playwright install chromium
npm run lint
npm run typecheck
npm test
npm run build
npm run test:e2e
npm run test:smoke
```

- `test:e2e` tests the production build in a browser, at phone and desktop size, with a mocked API and map.
- `test:smoke` tests it with the real API and database, which it starts itself on port 8100. It needs the database
  with imported places and `backend/.venv`. It can only read the database, and the LLM key is blanked, so it costs
  nothing.
- `npm run screenshots` takes the pictures in `docs/screenshots/` again.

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

Place data © OpenStreetMap contributors and Overture Maps Foundation, available under the
[Open Database License](https://www.openstreetmap.org/copyright). All sources, their licences and the required
credits are in [DATA_LICENSES.md](DATA_LICENSES.md). Hookah facts link to their own sources.
Map tiles by [OpenFreeMap](https://openfreemap.org), © [OpenMapTiles](https://www.openmaptiles.org/), data from
OpenStreetMap.
