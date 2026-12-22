## Reading the results

- **gpt-5.4-nano is clearly better than the rules**, mostly in what the rules don't try to do: recognizing
  requests that are not a search, and finding names. On finding the category, the rules are close behind, which
  makes them a usable fallback.
- **The scores after the first run are somewhat optimistic.** The first run (prompt 98bba968, 42 of 49) is the only
  one whose prompt was written without seeing any results. Later prompts were revised after earlier failures and
  measured on the same queries. No query from the cases is used as an example in the prompt, and a test checks
  that.
- **The current prompt (a0ee2bfb) understands names the model doesn't know.** Before, "Malacannes hardadır" was
  often unsupported. The 11 generated cases for this (5 names, 6 queries that must stay unsupported) were written
  before the prompt changed. Only the Malacannes query itself was also tried while changing it. All 11 pass. On the
  64 older dev cases the score stays 61.
- **The same change broke one brand.** "где ближайший макдональдс" now keeps the Cyrillic name instead of
  "McDonald's", so the search finds nothing. Starbucks and Burger King in Cyrillic still work. Not fixed yet.
- **Names that are also words for people are still unreliable**, such as "Qaynana" (mother-in-law), and
  "anam hardadır" (where is my mother) is read as a search for a place.
- **The rules went from 81% to 69% only because of the new cases.** They find no names and no unsupported requests
  by design, so they fail all 11. Their answers to the older cases are the same.
- **Prompt 1188b393 (task 03) added four attributes, driving time, times in words and a hunger rule.**
  The 15 generated cases for these were written before the prompt changed, and the prompt was tried only on other
  queries before its run. It fixed "acmışam, yaxında fast food" (no more invented `open_now`) and
  "yarım saat piyada" (2400 m). It read "half an hour walk" as 4000 m, and it gave "KFC" a category,
  which the rules for names forbid. The current prompt still does the second.
- **Prompt 3fa480d5 scored one query lower than 19d59650, on purpose.** The earlier prompt took "qəlyanaltı" (a
  snack) for "qəlyan" (hookah). Fixing it made "acmışam, yaxında fast food" come back with an invented
  `open_now`, fixed again by prompt 1188b393.
- **One or two borderline queries change with almost any edit of the prompt.** Differences that small between two
  prompts say little.
- **The generated cases have not been reviewed by a person yet.** The seed cases were written by hand.
- **The holdout cases are no longer fully blind.** They came after prompt 3fa480d5 and were never tuned on, but
  task 03 added the attributes study_friendly, group_friendly, board_games and desserts because the holdout
  queries are about such occasions. The prompt and the dev cases avoid the holdout's own words (a test checks
  that), so the new vocabulary is described with other words. Still, the holdout scores since then are
  somewhat optimistic, and a fresh holdout set would measure it better. Ten queries are too few for a precise
  number in any case.
- **The holdout labels predate the new attributes**, so attribute precision is reported for the dev cases only.
  Prompt 1188b393 gave the domino query `board_games` and `group_friendly`, the study query `study_friendly`
  and the Napoleon query `desserts`. The labels don't have them.
- **gpt-5.4-nano with prompt 3fa480d5 answered the holdout on 2026-12-17 with `--resume`**: the same prompt and
  settings. Its other 49 answers are the ones from 2026-12-16 shown in the Date row.
- **One failure was not the model's fault.** With `maximum: 10000` in the JSON schema, "15 km" came back as
  1500: strict mode doesn't let the model write 15000, so it stops one digit earlier. The limit is now applied
  in code. This raised prompt 19d59650 from 46 to 47 correct answers.
- **The free Nemotron model understood every query it answered (34 of 34), but didn't answer the other 15 within
  10 s**, the same limit as in the API. Its 69% shows how available the free model was during one run, not how
  well it understands. In the API, the rules would have answered those 15.
- Free Gemma 4 has no results: it refused every request (429).
- Latency is the time of the API requests alone, without waiting for rate limits. Requests that timed out are
  not part of it.
