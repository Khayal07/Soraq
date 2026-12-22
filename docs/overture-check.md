# Can Overture Maps places fix the gaps in OSM?

Investigation only, 2026-12-22. Nothing in the app, the database or the schema was changed.

- Overture places, release **2026-12-16.0**, cut to the 12 raions (OSM boundaries): 27,426 places of all kinds.
- OSM: the imported file of 2026-12-15, 2,996 places. Edit dates were fetched on 2026-12-22.
- Matching rules and their limits are at the end.

## Answer

**Yes for the number of places, not yet proven for quality.** Overture has about 3,900 food, drink and
hookah places in Baku that OSM lacks, among them 213 çayxanas (OSM has 104) and 57 hookah lounges (OSM has 9).
But it can't say which of them still exist:

- Nearly everything (94%) comes from Meta, that is from Facebook pages. New places have the same
  kind of links that looked outdated in the app.
- The update date and `operating_status` don't help (see below). Only `confidence` is left.
- Every record has a single source, so no place is confirmed by a second one.

**Fill in `exists` in `overture-check.csv` before deciding on an import.**

## Baku

| Category | OSM | Overture | OSM places also in Overture | New, not in OSM | New, confidence ≥ 0.5 | ≥ 0.7 | ≥ 0.9 |
|---|---:|---:|---:|---:|---:|---:|---:|
| chayxana | 104 | 254 | 10 | **213** | 135 | 45 | 10 |
| hookah_lounge | 9 | 66 | 3 | **57** | 37 | 15 | 0 |
| coffee_shop | 182 | 399 | 84 | 285 | 219 | 129 | 29 |
| cafe | 904 | 614 | 163 | 494 | 336 | 162 | 30 |
| restaurant | 1,346 | 3,034 | 605 | 2,154 | 1,684 | 991 | 291 |
| fast_food | 217 | 185 | 68 | 131 | 101 | 65 | 10 |
| bar | 226 | 752 | 100 | 605 | 457 | 243 | 67 |
| tobacco_shop | 8 | 27 | 2 | 23 | 19 | 12 | 4 |
| **All** | **2,996** | **5,331** | **1,035** | **3,944** | 2,975 | 1,655 | 440 |

"New" leaves out duplicates, 140 doubtful pairs and places on a map pin that at least 10 places share (often a default position). "Also in Overture" counts a
match in any of the 8 categories; 79 more OSM places are in Overture under some other type.

- **Overture adds to OSM, it can't replace it:** 63% of the OSM places are not in Overture, and 94 of the 104 çayxanas.
- **Your guess about çayxanas was right:** 154 of the 254 have the type `tea_room`. The other 100 were found by our
  name rules: 46 filed as cafe, 20 as restaurant, 17 as hookah bar, 17 as something else. The type also helps
  the other way: 63 `tea_room` places have no tea word in the name (Puste, Tuqay, Titanik).
- **OSM may hide çayxanas too:** 23 places that are cafe or restaurant in our data are çayxanas in Overture.
- **Contacts:** 72% of the new places have a phone number (12% of the OSM places do), but only 21% have a website of any
  kind. Most of the others have only a Facebook link.

### Source, confidence, date, status

| Source | Overture places in our categories | New (with duplicates) | Update date means |
|---|---:|---:|---|
| Meta | 5,023 | 3,864 | date of the data delivery, 90% are 2026-12-07 |
| Foursquare | 239 | 174 | differs per place, 2024 to 2026 |
| Uberall | 34 | 22 | December 2026 |
| Microsoft | 26 | 17 | differs per place, 2023 to 2025 |
| AllThePlaces | 9 | 6 | date of the crawl |

| Confidence | < 0.5 | 0.5 | 0.6 | 0.7 | 0.8 | 0.9+ |
|---|---:|---:|---:|---:|---:|---:|
| Places | 1,155 | 882 | 739 | 998 | 713 | 844 |
| Also in OSM | 10% | 11% | 14% | 21% | 28% | 44% |

- **Confidence means something:** the share that OSM knows too rises with it, clearly from 0.7 on.
- **It is lower for what we need most:** the median is 0.55 for çayxanas and 0.59 for hookah lounges, against 0.71 for
  restaurants. One high threshold for everything would remove most çayxanas.
- **It is not comparable between sources:** Foursquare gives all its food places here the same value, 0.77.
- **The update date is useless for Meta**, so it must never be shown as "last checked".
- **`operating_status` is useless here:** 136 of 27,426 places have one, all "open". No place is marked as closed.
  Example: OSM says Second Cup near 28 May is no longer in use (edited 2026-12-04), Overture still lists it, with
  confidence 0.52 and no status.
- **Some positions are wrong:** 605 places of all kinds share three identical pins, 44 of them in our categories.

### Check against the hookah venues found on the web (task 04)

13 of those 35 venues had no OSM match. Overture has 8 of them under the same name, but only
Shisha Club is filed as hookah; the others are mostly bars and restaurants. Two have very low confidence: Anazya 0.27 and AVAZ 0.08. So a
threshold also removes real places, and Overture doesn't replace `has_hookah`.

## Within 1 km of the 28 May metro station

Center: the OSM station node, 40.37986, 49.84864.

| Category | OSM | Overture | OSM places also in Overture | New, not in OSM | New, confidence ≥ 0.5 | ≥ 0.7 | ≥ 0.9 |
|---|---:|---:|---:|---:|---:|---:|---:|
| chayxana | 1 | 18 | 1 | **14** | 7 | 2 | 1 |
| hookah_lounge | 4 | 9 | 1 | **7** | 5 | 2 | 0 |
| coffee_shop | 40 | 74 | 25 | 45 | 34 | 24 | 6 |
| cafe | 46 | 106 | 23 | 79 | 56 | 31 | 5 |
| restaurant | 74 | 323 | 47 | 237 | 176 | 110 | 35 |
| fast_food | 26 | 24 | 12 | 17 | 12 | 6 | 2 |
| bar | 34 | 101 | 21 | 79 | 56 | 26 | 8 |
| tobacco_shop | 4 | 8 | 2 | 6 | 4 | 2 | 0 |
| **All** | **229** | **663** | **132** | **482** | 348 | 201 | 57 |

Sources: Meta 614, Foursquare 38, Microsoft 7, Uberall 4. Status: 4 "open" (all Uberall), the rest empty.
Meta dates: 552 from December, 39 from November, 23 from October 2026.

### The OSM çayxanas there

**There is only one within 1 km of the station, not three.** Three more are just outside, so a starting point up to
250 m away gives between 1 and 4. That probably explains the 3 results.

| Çayxana | Distance | Last edit | Notes |
|---|---:|---|---|
| [Pi Art Kafe](https://www.openstreetmap.org/node/5026723422) | 507 m | 2023-06-25 | the only one with a Facebook link, unchanged since 2017; named "Aksent" from 2021 to 2023 |
| [145Çay Evi](https://www.openstreetmap.org/node/4316817496) | 1,040 m | 2022-06-07 | |
| ["Buta" Çay evi](https://www.openstreetmap.org/node/4303019965) | 1,046 m | 2016-07-14 | never edited since it was added |
| ["Lik" Çay Club](https://www.openstreetmap.org/node/4303024311) | 1,058 m | 2016-07-14 | never edited since it was added |

Overture has only the first one.

## The list to check: `overture-check.csv`

This file is not in the repository, see [Licence duties](#licence-duties). 40 places: all 13 usable çayxanas and all 7 hookah lounges, plus 12 cafes, 4 coffee shops and 4 restaurants drawn at random within
confidence bands. None matches a named OSM object nearby, of any type, not only the ones we import.

| Confidence | < 0.5 | 0.5–0.65 | 0.65–0.8 | ≥ 0.8 |
|---|---:|---:|---:|---:|
| Rows | 12 | 13 | 7 | 8 |

- `website` is the Facebook or Instagram page when there is no other. `updated` is the delivery date for Meta.
- 5 rows have no address in Overture; the map position is there instead.
- Rows that look wrong were left in, because the sample must stay random: "Little Hearts Child Development Center" as a cafe,
  and "Maklaud Shisha", which is probably a shop. If a place exists but is something else, write that down too.
- 40 rows show a clear difference, not a fine one: even 8 out of 8 would only prove that at least about 70% exist.

## Recommendation

**Add Overture to OSM, if the check confirms it. Don't replace OSM.**

### Confidence threshold

Start with **0.5 for çayxanas and hookah lounges and 0.7 for the rest**. That gives 1,774 new places in Baku (135 çayxanas,
37 hookah lounges) and 211 near 28 May (7 and 5). These are starting values from the tables above, not measured
quality. Set the final ones from the `exists` column:

- Keep a band if about 80% or more of its rows exist.
- If çayxanas below 0.65 mostly don't exist, import fewer of them and check them by hand, as with hookah in task 04.

### How to merge

1. Keep the source and its id with every place (Overture's id is meant to stay the same between releases). OSM and
   Overture places stay separate rows, so either can be updated or removed alone. This needs a schema change.
2. **In both:** show the OSM place once. Fill empty fields such as the phone from Overture, never overwrite.
3. **Doubtful pairs:** a person decides, as in `hookah_matches.csv`. Don't import them before that.
4. **Only in Overture:** import above the threshold, without the default pins and duplicates. Rank them below
   equal OSM places and show that they are unconfirmed.
5. **Category:** the Overture type first, then our name rules. One change is needed: tobacco and vape shops must stay
   shops even with "shisha" or "qəlyan" in the name.
6. **Closed places:** Overture won't tell. A "this place is closed" button would help more than any field in the data.
7. Download each release and keep it: only the last two are online.

### Licence duties

Not legal advice; the sources are linked.

- **Meta, Microsoft, Uberall:** [CDLA Permissive 2.0](https://cdla.dev/permissive-2-0/). Whoever shares the data must
  include the licence text. Overture asks for the line
  ["Data from Meta. Available under CDLA Permissive 2.0"](https://docs.overturemaps.org/attribution/), and the same for the others.
- **AllThePlaces:** CC0, no duties.
- **Foursquare:** Apache 2.0. Needs the licence, a note about changes and the full
  [NOTICE text](https://opensource.foursquare.com/places-notice-txt/), for an API in its documentation. **Leave Foursquare out at first:**
  it is 4% of the places, and its confidence can't be used for filtering.
- **OSM:** the credit "© OpenStreetMap contributors" stays. Adding only places that OSM lacks is the
  case that the [OSMF guideline](https://osmfoundation.org/wiki/Licence/Community_Guidelines/Horizontal_Map_Layers_-_Guideline)
  names as needing share-alike. So treat the merged places as **ODbL**, and offer the data or the method that produces it
  (a public import script). The OSMF considers CDLA Permissive 2.0
  [compatible](https://osmfoundation.org/wiki/Licence/Licence_Compatibility). I found no such statement for Apache 2.0,
  one more reason to leave Foursquare out.
- **`overture-check.csv` itself** contains Overture data (Meta 38 rows, Microsoft 1, Foursquare 1, © Foursquare Labs, Inc.). It is not in the public
  repository. Whoever publishes it has to follow the duties above. The links are in this section.

## How it was done, and the limits

- **Categories:** Overture's `taxonomy` was translated to the matching OSM tags, then the rules in `categories.py` decided.
  (`categories` no longer exists in Overture.) Bakeries, dessert shops, internet cafes and airport lounges are left
  out, because the OSM import doesn't have them either.
- **"In both":** same name (the comparison from task 04) within 300 m, a similar name within 100 m, or the same phone number within 300 m.
- **Doubtful:** a similar name within 400 m, or a less similar one within 60 m.
- **Chance matches are rare:** with all positions moved by about 2 km, only 2 to 8 of the 5,331 places still matched.
- **"New" is slightly too high.** A place that changed its name counts as new, and so does one that has no name in OSM
  (4% of the OSM places).
- The files are in `data/raw/` (not in git). DuckDB ran in a temporary environment and was not added to the project.
