## Reading the results

- **gpt-5.4-nano is clearly better than the rules**, mostly in what the rules don't try to do: recognizing
  requests that are not a search, and finding names. On finding the category, the rules are close behind, which
  makes them a usable fallback.
- **The scores after the first run are somewhat optimistic.** The first run (prompt 98bba968, 42 of 49) is the only
  one whose prompt was written without seeing any results. Prompt 19d59650 was revised after its failures and
  measured on the same queries. No query from the cases is used as an example in the prompt, and a test checks
  that.
- **The current prompt scores one query lower than the one before it, on purpose.** The earlier prompt took
  "qəlyanaltı" (a snack) for "qəlyan" (hookah) and searched for hookah lounges. No case covers this. Fixing it made
  "acmışam, yaxında fast food" come back with an invented `open_now`, which search doesn't apply yet. Another
  wording also got 47 right, but took buying hookah for smoking it in a seed case, so it was dropped.
- **One or two borderline queries change with almost any edit of the prompt.** Differences that small between two
  prompts say little.
- **The generated cases have not been reviewed by a person yet.** The seed cases were written by hand.
- **The 10 holdout cases were added after the last prompt change**, so no prompt or rule was tuned on them.
  Ten queries are too few for a precise number. gpt-5.4-nano answered them on 2026-12-17 with `--resume`: the
  same prompt and settings, and its other 49 answers are the ones from 2026-12-16 shown in the Date row.
- **One failure was not the model's fault.** With `maximum: 10000` in the JSON schema, "15 km" came back as
  1500: strict mode doesn't let the model write 15000, so it stops one digit earlier. The limit is now applied
  in code. This raised prompt 19d59650 from 46 to 47 correct answers.
- **The free Nemotron model understood every query it answered (34 of 34), but didn't answer the other 15 within
  10 s**, the same limit as in the API. Its 69% shows how available the free model was during one run, not how
  well it understands. In the API, the rules would have answered those 15.
- Free Gemma 4 has no results: it refused every request (429).
- Latency is the time of the API requests alone, without waiting for rate limits. Requests that timed out are
  not part of it.
