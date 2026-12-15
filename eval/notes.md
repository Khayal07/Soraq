## Reading the results

- **The LLM is clearly better than the rules**, mostly in what the rules don't try to do: recognizing
  requests that are not a search, and finding names. On finding the category, the rules are close behind, which
  makes them a usable fallback.
- **The score of the current prompt is somewhat optimistic.** The prompt was revised once after the first run,
  based on its failures, and then measured on the same queries. The first run is the column "earlier prompt".
  No query from the cases is used as an example in the prompt, and a test checks that.
- **The generated cases have not been reviewed by a person yet.** The seed cases were written by hand.
- **One failure was not the model's fault.** With `maximum: 10000` in the JSON schema, "15 km" came back as
  1500: strict mode doesn't let the model write 15000, so it stops one digit earlier. The limit is now applied
  in code. This raised the current prompt from 46 to 47 correct answers.
- Latency is the time of the API requests alone, without waiting for rate limits.
