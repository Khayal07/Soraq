## Reading the results

- **gpt-5.4-nano is clearly better than the rules**, mostly in what the rules don't try to do: recognizing
  requests that are not a search, and finding names. On finding the category, the rules are close behind, which
  makes them a usable fallback.
- **The score of the current prompt is somewhat optimistic.** The prompt was revised once after the first run,
  based on its failures, and then measured on the same queries. The first run is the column "earlier prompt".
  No query from the cases is used as an example in the prompt, and a test checks that.
- **The generated cases have not been reviewed by a person yet.** The seed cases were written by hand.
- **One failure was not the model's fault.** With `maximum: 10000` in the JSON schema, "15 km" came back as
  1500: strict mode doesn't let the model write 15000, so it stops one digit earlier. The limit is now applied
  in code. This raised the current prompt from 46 to 47 correct answers.
- **The free Nemotron model understood every query it answered (34 of 34), but didn't answer the other 15 within
  10 s**, the same limit as in the API. Its 69% shows how available the free model was during one run, not how
  well it understands. In the API, the rules would have answered those 15.
- Free Gemma 4 has no results: it refused every request (429).
- Latency is the time of the API requests alone, without waiting for rate limits. Requests that timed out are
  not part of it.
