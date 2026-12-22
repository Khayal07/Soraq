import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { POST } from "@/app/api/search/route";
import { response } from "./sample";

const BODY = { query: "yaxında çayxana", lat: 40.371, lng: 49.8366, limit: 20 };
const backend = vi.fn<typeof fetch>();

function post(body: unknown, init: RequestInit = {}): Promise<Response> {
  return POST(
    new Request("http://localhost/api/search", {
      method: "POST",
      body: typeof body === "string" ? body : JSON.stringify(body),
      ...init,
    }),
  );
}

beforeEach(() => {
  vi.stubEnv("API_BASE_URL", "http://backend.internal:8000/");
  vi.stubGlobal("fetch", backend);
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  backend.mockReset();
});

async function code(answer: Response): Promise<[number, unknown]> {
  return [answer.status, await answer.json()];
}

describe("POST /api/search", () => {
  it("forwards the search and returns the answer", async () => {
    backend.mockResolvedValue(Response.json(response()));
    const answer = await post({ ...BODY, extra: "dropped" });

    expect(answer.status).toBe(200);
    expect(await answer.json()).toEqual(response());
    expect(answer.headers.get("cache-control")).toBe("no-store");
    const [url, init] = backend.mock.calls[0]!;
    expect(String(url)).toBe("http://backend.internal:8000/api/search");
    expect(JSON.parse(init!.body as string)).toEqual(BODY);
  });

  it.each([["not json"], [[]], ["null"], [{ ...BODY, query: "a".repeat(5000) }]])(
    "refuses %j without asking the backend",
    async (body) => {
      expect(await code(await post(body))).toEqual([422, { error: "invalid" }]);
      expect(backend).not.toHaveBeenCalled();
    },
  );

  it("turns a 422 into a code, without the details", async () => {
    backend.mockResolvedValue(Response.json({ detail: [{ msg: "secret" }] }, { status: 422 }));
    expect(await code(await post(BODY))).toEqual([422, { error: "invalid" }]);
  });

  it.each([
    ["is down", () => backend.mockRejectedValue(new TypeError("fetch failed backend.internal"))],
    ["fails", () => backend.mockResolvedValue(new Response("Traceback backend.internal", { status: 500 }))],
    ["sends no JSON", () => backend.mockResolvedValue(new Response("<html>"))],
  ])("says unreachable when the backend %s", async (_, arrange) => {
    arrange();
    expect(await code(await post(BODY))).toEqual([502, { error: "unreachable" }]);
  });

  it("says unreachable when API_BASE_URL is missing", async () => {
    vi.stubEnv("API_BASE_URL", "");
    expect(await code(await post(BODY))).toEqual([502, { error: "unreachable" }]);
    expect(backend).not.toHaveBeenCalled();
  });

  it("says timeout when the backend is too slow", async () => {
    backend.mockRejectedValue(new DOMException("too slow", "TimeoutError"));
    expect(await code(await post(BODY))).toEqual([504, { error: "timeout" }]);
  });

  it("stops the backend request when the browser cancels", async () => {
    const browser = new AbortController();
    backend.mockImplementation(
      (_, init) =>
        new Promise((_, reject) => {
          init!.signal!.addEventListener("abort", () => reject(init!.signal!.reason));
        }),
    );
    const answer = post(BODY, { signal: browser.signal });
    await vi.waitFor(() => expect(backend).toHaveBeenCalled());
    browser.abort();
    await answer;
    expect(backend.mock.calls[0]![1]!.signal!.aborted).toBe(true);
  });

  it("never logs the query or the coordinates", async () => {
    backend.mockResolvedValue(new Response("x", { status: 500 }));
    await post(BODY);
    const logged = JSON.stringify(vi.mocked(console.error).mock.calls);
    expect(logged).toContain("500");
    for (const secret of ["çayxana", "40.371", "49.8366"]) expect(logged).not.toContain(secret);
  });
});
