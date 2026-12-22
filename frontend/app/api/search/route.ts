import type { SearchErrorCode, SearchRequest } from "@/lib/api/types";

/**
 * The only door to the backend. The browser never learns its address, and errors carry a short
 * code instead of details. Queries and coordinates are never logged.
 */

// The backend gives the LLM 10 s and then answers with its own rules.
const TIMEOUT_MS = 20_000;
const MAX_BODY_LENGTH = 4000; // 300 characters, even if every one of them is escaped

const STATUS: Record<SearchErrorCode, number> = { invalid: 422, unreachable: 502, timeout: 504 };

function failure(error: SearchErrorCode): Response {
  return Response.json({ error }, { status: STATUS[error] });
}

export async function POST(request: Request): Promise<Response> {
  const search = readSearch(await request.text());
  if (!search) return failure("invalid");

  const base = process.env.API_BASE_URL;
  if (!base) {
    console.error("Search: API_BASE_URL is not set, see .env.example");
    return failure("unreachable");
  }

  try {
    const answer = await fetch(new URL("/api/search", base), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(search),
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(TIMEOUT_MS)]),
      cache: "no-store",
    });
    if (answer.status === 422) return failure("invalid");
    if (!answer.ok) {
      console.error(`Search: the backend answered ${answer.status}`);
      return failure("unreachable");
    }
    return Response.json(await answer.json(), { headers: { "Cache-Control": "no-store" } });
  } catch (error) {
    const name = error instanceof Error ? error.name : "unknown error";
    if (name === "TimeoutError") return failure("timeout");
    if (!request.signal.aborted) console.error(`Search: no answer from the backend (${name})`);
    return failure("unreachable");
  }
}

/** Only the known fields. Their values are checked by the backend. */
function readSearch(body: string): SearchRequest | null {
  if (body.length > MAX_BODY_LENGTH) return null;
  try {
    const { query, lat, lng, limit } = JSON.parse(body) as SearchRequest;
    if (query === undefined) return null;
    return { query, lat, lng, limit };
  } catch {
    return null;
  }
}
