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

Waiting for review: 16 venues, 31 candidate places.

## Places known to offer hookah

Before: the hookah lounges in OSM. After: these, and every place with a stored fact.

| Category | Before | After |
|---|---:|---:|
| hookah_lounge | 9 | 9 |
| restaurant | 0 | 4 |
| cafe | 0 | 1 |
| bar | 0 | 1 |
| **All** | 9 | 15 |

## Stored facts

| Place | Category | Hookah | Confidence | Method | Source |
|---|---|---|---|---|---|
| [Çanaqqala Restoranı](https://www.openstreetmap.org/node/1430715707) | restaurant | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/ru/1327/chanag-gala) |
| [High Boost Restoran](https://www.openstreetmap.org/node/9773585541) | restaurant | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/en/1811/high-boost-restaurant-amp-lounge) |
| [MALACANNES](https://www.openstreetmap.org/node/5840357560) | restaurant | yes | high | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/ru/1809) |
| [Park Çinar kafe](https://www.openstreetmap.org/node/4487100089) | cafe | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/ru/1779/cafe-park-chinar) |
| [Pit Stop](https://www.openstreetmap.org/node/5659140521) | restaurant | yes | medium | web_catalog | [restaurant directory](https://restaurantguru.com/Pit-Stop-Baku-7) |
| [Xurma](https://www.openstreetmap.org/node/4718300592) | bar | yes | medium | web_catalog | [venue catalog (CityLife.az)](https://citylife.az/place/ru/977/xurma) |
| [Absheron Lounge (loungekey/priority pass)](https://www.openstreetmap.org/node/12252360701) | bar | no | high | manual | [link](https://www.prioritypass.com/lounges/azerbaijan/baku-heydar-aliyev-intl/gyd-absheron-lounge) |

## Waiting for review

Write `accept` or `reject` in the `review` column of
`data/enrichment/hookah_matches.csv`, then run the import again. Until then these places
are not used.

| Venue | Candidate | Category | Score | Why it is not clear |
|---|---|---|---:|---|
| Nur Lounge (Fairmont Baku) | [Ramin Nur Şadlıq Sarayı](https://www.openstreetmap.org/node/3713207308) | restaurant | 0.80 | only a part of the name matches; on another street: Nur Kafe (2 Aprel \\ Pişəvari küç.), Nur Restoran (Kürdəxanı şossesi), Nur Kafe (Məhərrəm Seyidov küç.), NUR Lounge Ağ Şəhər (2-ci fəvvarələr küçəsi) |
| Magic club | [Alximik Magic Bar](https://www.openstreetmap.org/node/7006580086) | bar | 0.80 | only a part of the name matches |
| Cay Evi 145 | [145Çay Evi](https://www.openstreetmap.org/node/4316817496) | chayxana | 1.00 | chain with several branches |
| Saperavi | [Saperavi Gürcü Mətbəxi](https://www.openstreetmap.org/node/4820560721) | restaurant | 0.80 | only a part of the name matches |
| Movida lounge and dining | [Movida Restoran](https://www.openstreetmap.org/node/4588489192) | restaurant | 1.00 | several places with this name; on another street: Movida Pub (Bahruz Nuriyev) |
|  | [Movida Plaza](https://www.openstreetmap.org/way/287046719) | restaurant | 0.80 | several places with this name; on another street: Movida Pub (Bahruz Nuriyev) |
|  | [Movida Plaza](https://www.openstreetmap.org/node/4198247449) | restaurant | 0.80 | several places with this name; on another street: Movida Pub (Bahruz Nuriyev) |
| Mojo club | [Mojo](https://www.openstreetmap.org/node/4772688013) | bar | 1.00 | several places with this name |
|  | [MOJO Beach Club](https://www.openstreetmap.org/node/14008536771) | restaurant | 0.80 | several places with this name |
| Mugam club | [Muğam Restoran](https://www.openstreetmap.org/way/1063385686) | restaurant | 1.00 | several places with this name; on another street: Muğam Ocağı Restoran (Babək pr.) |
|  | [Mugam Club Restaurant](https://www.openstreetmap.org/node/3034051293) | restaurant | 1.00 | several places with this name; on another street: Muğam Ocağı Restoran (Babək pr.) |
| Pakhlava | [Pakhlava](https://www.openstreetmap.org/node/4366727290) | bar | 1.00 | several places with this name; this one is on the same street |
|  | [Paxlava Kafe](https://www.openstreetmap.org/node/4509010282) | cafe | 1.00 | several places with this name; this one is on the same street |
|  | [Paxlava Kafe](https://www.openstreetmap.org/node/5138972921) | cafe | 1.00 | several places with this name |
|  | [Pakhlava House](https://www.openstreetmap.org/node/6525306987) | cafe | 0.80 | several places with this name |
| Palid cafe & restaurant | [Palid Kafe](https://www.openstreetmap.org/node/4396623056) | cafe | 1.00 | several places with this name |
|  | [Palıd Restoran](https://www.openstreetmap.org/node/11167593574) | restaurant | 1.00 | several places with this name |
| Hollywood (entertainment center) | [hollywood](https://www.openstreetmap.org/node/11266857871) | restaurant | 1.00 | chain with several branches |
|  | [Hollywood Cinema Restoranı](https://www.openstreetmap.org/node/4512306333) | restaurant | 0.80 | chain with several branches |
|  | [Hollywood Şadlıq Sarayı](https://www.openstreetmap.org/node/4546991193) | restaurant | 0.80 | chain with several branches |
|  | [Badam Lounge by Hollywood](https://www.openstreetmap.org/node/13189421684) | restaurant | 0.80 | chain with several branches |
| Passage 145 | [Passage 145](https://www.openstreetmap.org/node/5724653321) | restaurant | 1.00 | chain with several branches |
| Çay Bağı 145 (Tea Garden 145) | [Chay Baghi 145](https://www.openstreetmap.org/way/624702751) | cafe | 1.00 | chain with several branches |
| Liman Terrace Lounge & Restaurant | [Liman](https://www.openstreetmap.org/node/3120339012) | cafe | 0.80 | only a part of the name matches |
|  | [Terrace lounge](https://www.openstreetmap.org/node/4589642393) | cafe | 0.80 | only a part of the name matches |
|  | [TERRACE lounge](https://www.openstreetmap.org/node/5995925787) | cafe | 0.80 | only a part of the name matches |
|  | [Liman Kafe](https://www.openstreetmap.org/node/11298590187) | cafe | 0.80 | only a part of the name matches |
| Nalbaki | [Nəlbəki Restoranı](https://www.openstreetmap.org/node/9828954395) | restaurant | 1.00 | several places with this name |
|  | [Nəlbəki Restoranı](https://www.openstreetmap.org/node/9967260050) | restaurant | 1.00 | several places with this name |
| Arena Sports Bar | [Arena Pub](https://www.openstreetmap.org/node/10302993992) | bar | 0.80 | only a part of the name matches |
| FRIENDS Game & Cinema Center | [Friends](https://www.openstreetmap.org/node/11881148526) | cafe | 0.80 | only a part of the name matches; on another street: Friends (Məhəmməd Əmin Rəsulzadə küç.) |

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
