# Attribute data report: Baku

Attributes computed from OSM tags at import. A missing tag means unknown, never no.

- Places: 2996
- Source: © OpenStreetMap contributors, ODbL

## Attributes

| Attribute | From | Yes | No | Unknown |
|---|---|---:|---:|---:|
| wifi | `internet_access` | 426 (14%) | 6 (0%) | 2564 (86%) |
| outdoor_seating | `outdoor_seating` | 96 (3%) | 62 (2%) | 2838 (95%) |
| desserts | `cuisine`: cake, dessert, ice_cream, confectionery, pastry | 37 (1%) | 0 (0%) | 2959 (99%) |
| late_night | `opening_hours`: open between 00:00 and 05:00 | 188 (6%) | 301 (10%) | 2507 (84%) |

Places with the attribute, by category:

| Category | Places | wifi | outdoor_seating | desserts | late_night |
|---|---:|---:|---:|---:|---:|
| restaurant | 1346 | 126 | 25 | 8 | 69 |
| cafe | 904 | 83 | 18 | 6 | 25 |
| bar | 226 | 49 | 1 | 1 | 42 |
| fast_food | 217 | 21 | 4 | 4 | 17 |
| coffee_shop | 182 | 133 | 48 | 18 | 23 |
| chayxana | 104 | 13 | 0 | 0 | 7 |
| hookah_lounge | 9 | 1 | 0 | 0 | 3 |
| tobacco_shop | 8 | 0 | 0 | 0 | 2 |

## Opening hours

Every search result gets `open_status`: open, closed or unknown. Unknown is never treated
as closed.

| | Places | Share |
|---|---:|---:|
| With `opening_hours` | 494 | 16% |
| Understood | 489 | 16% |
| Not understood, status unknown | 5 | 0% |

Not understood:

- `Mo-Tu 11:00-01:00; We-Th 11:00-02:00; Fr-Sa-11:00-03:00; Su 11:00-02:00` (2)
- `All week 08:30 - 00:00` (1)
- `Mo-Su 09:00-09:00, 24:00-00:00` (1)
- `Mo-We 10:00-23:59,\nTh-Su 09:00-23:59` (1)

## Notes

Written by hand; rerunning the import with `--attribute-report` replaces this file.

- Most places have no attribute data. A requested attribute raises places known to have it and lowers places
  known not to have it, but never removes a place without data.
- Coffee shops are the best covered: 133 of 182 have Wi-Fi. For most other kinds of place, a Wi-Fi request
  changes the order of few results.
- `late_night` is decided on the 7 days from the import date. Only seasonal rules depend on that date: one place
  (`May-Sep`, closes at 18:00).
- Public holidays (`PH`) never apply: the opening-hours library has no calendar for Azerbaijan. Two places use
  `PH` as extra open days, so nothing changes for them.
