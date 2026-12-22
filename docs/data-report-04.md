# Hookah enrichment report: Baku

Which places offer hookah, from web pages found by hand. Rebuild it after a review:
`python -m scripts.import_enrichment --report ../docs/data-report-04.md`.

- Places: © OpenStreetMap contributors, ODbL
- Facts: each one links to its source; no text is copied from there

## Matches

Venues found on the web, matched to OSM places by name and street.

| Status | Venues |
|---|---:|
| matched | 6 |
| ambiguous | 16 |
| no_match | 13 |

Waiting for review: 0 venues, 0 candidate places.

## Places known to offer hookah

Before: the hookah lounges in OSM. After: these, and every place with a stored fact.

| Category | Before | After |
|---|---:|---:|
| hookah_lounge | 9 | 9 |
| restaurant | 0 | 8 |
| bar | 0 | 3 |
| cafe | 0 | 2 |
| chayxana | 0 | 1 |
| **All** | 9 | 23 |

## Stored facts

| Place | Category | Hookah | Confidence | Method | Source |
|---|---|---|---|---|---|
| [145Çay Evi](https://www.openstreetmap.org/node/4316817496) | chayxana | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/en/963) |
| [Çanaqqala Restoranı](https://www.openstreetmap.org/node/1430715707) | restaurant | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/ru/1327/chanag-gala) |
| [Chay Baghi 145](https://www.openstreetmap.org/way/624702751) | cafe | yes | low | web_catalog | [review aggregator](https://app.wanderlog.com/place/details/835758) |
| [High Boost Restoran](https://www.openstreetmap.org/node/9773585541) | restaurant | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/en/1811/high-boost-restaurant-amp-lounge) |
| [MALACANNES](https://www.openstreetmap.org/node/5840357560) | restaurant | yes | high | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/ru/1809) |
| [Mojo](https://www.openstreetmap.org/node/4772688013) | bar | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/en/1766/mojo-club) |
| [Movida Restoran](https://www.openstreetmap.org/node/4588489192) | restaurant | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/en/1604/movida-lounge-and-dining) |
| [Mugam Club Restaurant](https://www.openstreetmap.org/node/3034051293) | restaurant | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/en/190/mugam-club) |
| [Nəlbəki Restoranı](https://www.openstreetmap.org/node/9828954395) | restaurant | yes | low | web_catalog | [review aggregator](https://wanderlog.com/place/details/2945400/nalbaki) |
| [Nəlbəki Restoranı](https://www.openstreetmap.org/node/9967260050) | restaurant | yes | low | web_catalog | [review aggregator](https://wanderlog.com/place/details/2945400/nalbaki) |
| [Pakhlava](https://www.openstreetmap.org/node/4366727290) | bar | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/ru/1300/pakhlava) |
| [Park Çinar kafe](https://www.openstreetmap.org/node/4487100089) | cafe | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/ru/1779/cafe-park-chinar) |
| [Passage 145](https://www.openstreetmap.org/node/5724653321) | restaurant | yes | low | web_catalog | [news article](https://citylife.az/magazine-content/ru/518/otkrylsya-restoran-passage-145) |
| [Xurma](https://www.openstreetmap.org/node/4718300592) | bar | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/ru/977/xurma) |
| [Absheron Lounge (loungekey/priority pass)](https://www.openstreetmap.org/node/12252360701) | bar | no | high | manual | [link](https://www.prioritypass.com/lounges/azerbaijan/baku-heydar-aliyev-intl/gyd-absheron-lounge) |

## Waiting for review

Write `accept` or `reject` in the `review` column of
`data/enrichment/hookah_matches.csv`, then run the import again. Until then these places
are not used.

| Venue | Candidate | Category | Score | Why it is not clear |
|---|---|---|---:|---|

## Venues without a match

Not in OSM under a similar name, or closed.

- Basqa yer: no place with a similar name
- Cafe el Toro: no place with a similar name
- Anazya: no place with a similar name
- Passage 1901: no place with a similar name
- Passion club: no place with a similar name
- Shisha Club: no place with a similar name
- 5 Hundred: no place with a similar name
- Maya Mexican Restaurant & Bar: no place with a similar name
- Avaz Dining & Lounge: no place with a similar name
- Cafe Vienna Baku: no place with a similar name
- Arabica Lounge: no place with a similar name
- Women Cafe Mandarin: no place with a similar name
- Come In Club: no place with a similar name

## Link check

All 35 links in `web_hookah_venues.csv` were opened once on 2026-12-18.

Six CityLife links were broken (404). The short form opens the page of the same venue, so the file
now has that one:

| Venue | Old link | New link |
|---|---|---|
| Malacannes | `https://citylife.az/place/ru/1809/trps.me/dokuctru` | https://citylife.az/place/ru/1809 |
| Cafe el Toro | `https://citylife.az/place/en/1130/place-image/cafe-el-toro` | https://citylife.az/place/en/1130 |
| Cay Evi 145 | `https://citylife.az/place/en/963/place-image/trps.me/trps.me/parasut-en` | https://citylife.az/place/en/963 |
| Maya Mexican Restaurant & Bar | `https://citylife.az/place/en/1705/place-image/trps.me/popup-cl-en` | https://citylife.az/place/en/1705 |
| Arabica Lounge | `https://citylife.az/place/en/253/place-image/trps.me/citylife-en` | https://citylife.az/place/en/253 |
| Palid cafe & restaurant | `https://citylife.az/place/ru/2018/place-image/palid-cafe-restaurant` | https://citylife.az/place/ru/2018 |

Three links still don't open the page and were left as they are:

| Venue | Link | What happens |
|---|---|---|
| Pitstop Shisha & Lounge | https://restaurantguru.com/Pit-Stop-Baku-7 | 503, the site blocks automated requests; it may open in a browser |
| Liman Terrace Lounge & Restaurant | https://restaurantguru.com/amp/Liman-Terrace-Lounge-and-Restaurant-Baku | The same |
| Arena Sports Bar | https://redirect.foursquare.com/jeremye8469038/list/bar | Asks for a Foursquare login |
