# Data sources and licences

Soraq combines open data about places in Baku. The combined place data is available under the
[Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/) (ODbL).

This page is not legal advice. It covers the data, not the code.

## Sources

| Source | What we use | Licence |
|---|---|---|
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Most places, the borders of the raions | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) |
| [Overture Maps Foundation](https://overturemaps.org), places theme | Places that OpenStreetMap lacks, and missing phone numbers and websites | See below |
| Web pages about hookah | Only the fact that a place offers hookah, with a link to the page | Linked at each fact |
| Hand checks in `data/enrichment/place_checks.csv` | Whether a place is still there | ODbL 1.0, as part of the combined data |

Required lines:

- © OpenStreetMap contributors
- Overture Maps Foundation, overturemaps.org
- Data from Meta. Available under [CDLA Permissive 2.0](https://cdla.dev/permissive-2-0/).
- Data from Microsoft. Available under [CDLA Permissive 2.0](https://cdla.dev/permissive-2-0/).
- Data from Uberall. Available under [CDLA Permissive 2.0](https://cdla.dev/permissive-2-0/).
- Data from AllThePlaces. Available under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

The full text of the CDLA Permissive 2.0 is in
[licenses/CDLA-Permissive-2.0.txt](licenses/CDLA-Permissive-2.0.txt). Whoever passes on the data has to include it.

The app names the same sources on its page `/credits`, which is linked from the map and from the end of the list. Only
the hand checks are missing there, because they are our own.
Map tiles have their own credit on the map: OpenFreeMap, © OpenMapTiles, data from OpenStreetMap.

## What we leave out

The import uses only records under CDLA Permissive 2.0 or CC0 1.0 (`ALLOWED_LICENSES` in
`backend/app/services/overture_rules.py`). So Foursquare's places (Apache 2.0) are not used, and neither is any
source that Overture adds later under another licence.

If a new release brings another source under these two licences, the import report names it. Add it to the lines above
and to `frontend/app/credits/page.tsx`.

## How to get the combined data

ODbL asks whoever uses a changed database in public to offer it, or the way to make it. The way is in this
repository: the import scripts, their rules and the hand-collected files are public. The steps are in the
[README](README.md#setup), the numbers in [docs/data-report-06.md](docs/data-report-06.md).

If you use the combined data, credit OpenStreetMap and the sources above, and keep it under the ODbL.
