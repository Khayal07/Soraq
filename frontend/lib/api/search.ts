import type { SearchErrorCode, SearchRequest, SearchResponse } from "./types";

// A little longer than the server's own limit, so that its answer normally comes first.
const TIMEOUT_MS = 25_000;

export class SearchError extends Error {
  constructor(readonly code: SearchErrorCode) {
    super(code);
  }
}

const CODES: Partial<Record<number, SearchErrorCode>> = { 422: "invalid", 504: "timeout" };

/** Asks our own server, which passes the search on to the API. Throws SearchError. */
export async function searchPlaces(
  request: SearchRequest,
  signal: AbortSignal,
): Promise<SearchResponse> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS);
  try {
    const answer = await fetch("/api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
      signal: AbortSignal.any([signal, timeout]),
    });
    if (!answer.ok) throw new SearchError(CODES[answer.status] ?? "unreachable");
    return (await answer.json()) as SearchResponse;
  } catch (error) {
    if (error instanceof SearchError) throw error;
    throw new SearchError(timeout.aborted ? "timeout" : "unreachable");
  }
}
