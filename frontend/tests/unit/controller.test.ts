import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SearchError } from "@/lib/api/search";
import type { SearchRequest, SearchResponse } from "@/lib/api/types";
import { FOUNTAIN_SQUARE, type Coordinates } from "@/lib/baku";
import { LocationError } from "@/lib/geolocation";
import { SearchController, SLOW_AFTER_MS } from "@/lib/search-controller";
import { place, response } from "./sample";

const HOME: Coordinates = { lat: 40.41, lng: 49.86 };

type Call = {
  request: SearchRequest;
  signal: AbortSignal;
  answer: (value: SearchResponse) => void;
  fail: (error: unknown) => void;
};

function setup({ allowed = false } = {}) {
  const calls: Call[] = [];
  const location: { found: (point: Coordinates) => void; fail: (error: unknown) => void }[] = [];
  const pushed: string[] = [];
  const controller = new SearchController({
    search: (request, signal) =>
      new Promise((answer, fail) => calls.push({ request, signal, answer, fail })),
    locate: () => new Promise((found, fail) => location.push({ found, fail })),
    mayLocate: async () => allowed,
    push: (query) => pushed.push(query),
  });
  return { controller, calls, location, pushed, state: controller.getState };
}

const settle = () => vi.advanceTimersByTimeAsync(0);
const named = (name: string) => response({ results: [place({ name })] });

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

describe("location", () => {
  it("is asked for on the first search, and only then", async () => {
    const { controller, calls, location, state, pushed } = setup();
    expect(location).toHaveLength(0);

    controller.submit("  çayxana ");
    await settle();
    expect(state().phase).toBe("locating");
    expect(calls).toHaveLength(0);

    location[0]!.found(HOME);
    await settle();
    expect(calls[0]!.request).toEqual({ query: "çayxana", ...HOME, limit: 20 });
    expect(state().point).toEqual({ ...HOME, source: "device" });

    controller.submit("bar");
    await settle();
    expect(location).toHaveLength(1);
    expect(calls[1]!.request.lat).toBe(HOME.lat);
    expect(pushed).toEqual(["çayxana", "bar"]);
  });

  it.each(["denied", "unavailable"] as const)("%s: searches from Fountain Square", async (kind) => {
    const { controller, calls, location, state } = setup();
    controller.submit("çayxana");
    await settle();
    location[0]!.fail(new LocationError(kind));
    await settle();

    expect(state().pointNotice).toBe(kind);
    expect(state().point).toEqual({ ...FOUNTAIN_SQUARE, source: "default" });
    expect(calls[0]!.request.lat).toBe(FOUNTAIN_SQUARE.lat);

    controller.submit("bar");
    await settle();
    expect(location).toHaveLength(1); // not asked again
  });

  it("outside Baku: says so and searches from Fountain Square", async () => {
    const { controller, calls, location, state } = setup();
    controller.submit("çayxana");
    await settle();
    location[0]!.found({ lat: 40.68, lng: 46.36 });
    await settle();

    expect(state().pointNotice).toBe("outside");
    expect(calls[0]!.request).toMatchObject(FOUNTAIN_SQUARE);
  });

  it("a person can ignore the question, and a late answer changes nothing", async () => {
    const { controller, calls, location, state } = setup();
    controller.submit("çayxana");
    await settle();
    controller.skipLocation();
    await settle();
    expect(calls[0]!.request).toMatchObject(FOUNTAIN_SQUARE);

    location[0]!.found(HOME);
    await settle();
    expect(calls).toHaveLength(1);
    expect(state().point.source).toBe("default");
  });

  it("is never asked for when a link is opened", async () => {
    const { controller, calls, location } = setup();
    controller.open("çayxana");
    await settle();
    expect(location).toHaveLength(0);
    expect(calls[0]!.request).toMatchObject(FOUNTAIN_SQUARE);
  });

  it("is used when a link is opened and the browser already allows it", async () => {
    const { controller, calls, location } = setup({ allowed: true });
    controller.open("çayxana");
    await settle();
    location[0]!.found(HOME);
    await settle();
    expect(calls[0]!.request).toMatchObject(HOME);
  });

  it("can be asked for with the button, before and after a search", async () => {
    const { controller, calls, location, state } = setup();
    void controller.useDevice();
    await settle();
    location[0]!.found(HOME);
    await settle();
    expect(state().phase).toBe("idle");
    expect(state().point.source).toBe("device");
    expect(calls).toHaveLength(0);

    controller.submit("bar");
    await settle();
    calls[0]!.answer(response());
    await settle();
    void controller.useDevice();
    await settle();
    location[1]!.found({ lat: 40.42, lng: 49.87 });
    await settle();
    expect(calls[1]!.request).toMatchObject({ query: "bar", lat: 40.42 });
  });
});

describe("the map", () => {
  it("sets the point and repeats the search", async () => {
    const { controller, calls, state, location } = setup();
    controller.pick(HOME);
    expect(state().phase).toBe("idle");
    controller.submit("bar");
    await settle();
    expect(location).toHaveLength(0); // the person already chose a point
    calls[0]!.answer(response());
    await settle();

    controller.pick({ lat: 40.4, lng: 49.85 });
    await settle();
    expect(calls[1]!.request).toMatchObject({ query: "bar", lat: 40.4, lng: 49.85 });
    expect(state().response).not.toBeNull(); // the same question: the old list stays meanwhile
  });

  it("refuses a point outside Baku", async () => {
    const { controller, state } = setup();
    controller.pick({ lat: 40.1, lng: 50.3 });
    expect(state().pointNotice).toBe("tapOutside");
    expect(state().point.source).toBe("default");
    controller.pick(HOME);
    expect(state().pointNotice).toBeNull();
  });
});

describe("searching", () => {
  async function started(...queries: string[]) {
    const all = setup();
    all.controller.pick(HOME); // no location question
    for (const query of queries) {
      all.controller.submit(query);
      await settle();
    }
    return all;
  }

  it("cancels the previous request, and its answer never wins", async () => {
    const { calls, state } = await started("first", "second");
    expect([calls[0]!.signal.aborted, calls[1]!.signal.aborted]).toEqual([true, false]);

    calls[1]!.answer(named("new"));
    await settle();
    calls[0]!.answer(named("old"));
    await settle();
    expect(state().response!.results[0]!.name).toBe("new");
    expect(state().query).toBe("second");
  });

  it("an old failure doesn't replace a newer search either", async () => {
    const { calls, state } = await started("first", "second");
    calls[0]!.fail(new SearchError("unreachable"));
    await settle();
    expect([state().phase, state().error]).toEqual(["loading", null]);
  });

  it("a new question clears the old answer", async () => {
    const { controller, calls, state } = await started("first");
    calls[0]!.answer(named("old"));
    await settle();
    controller.select(1);
    controller.submit("second");
    expect([state().response, state().selectedId]).toEqual([null, null]);
  });

  it("notices when it is slow", async () => {
    const { calls, state } = await started("x");
    await vi.advanceTimersByTimeAsync(SLOW_AFTER_MS - 1);
    expect(state().slow).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    expect(state().slow).toBe(true);
    calls[0]!.answer(response());
    await settle();
    expect([state().phase, state().slow]).toEqual(["done", false]);
  });

  it("shows an error and can try again", async () => {
    const { controller, calls, state, pushed } = await started("x");
    calls[0]!.fail(new SearchError("timeout"));
    await settle();
    expect([state().phase, state().error]).toEqual(["error", "timeout"]);
    controller.submit("x");
    await settle();
    expect([state().phase, state().error]).toEqual(["loading", null]);
    expect(pushed).toEqual(["x"]); // the same query is not a new page
  });

  it("an unexpected error is not swallowed silently", async () => {
    const { calls, state } = await started("x");
    calls[0]!.fail(new Error("bug"));
    await settle();
    expect(state().error).toBe("unreachable");
  });

  it("asks for text first", async () => {
    const { controller, calls, state } = await started();
    controller.submit("   ");
    expect(state().blank).toBe(true);
    expect(calls).toHaveLength(0);
    controller.submit("x");
    expect(state().blank).toBe(false);
  });

  it("refuses more than 300 characters, also from a link", async () => {
    const { controller, calls, state } = await started();
    controller.open("a".repeat(301));
    await settle();
    expect([state().phase, state().error]).toEqual(["error", "invalid"]);
    expect(calls).toHaveLength(0);
    controller.open("a".repeat(300));
    await settle();
    expect(calls).toHaveLength(1);
  });

  it("going back to the start page stops everything", async () => {
    const { controller, calls, state } = await started("x");
    controller.open("");
    expect(calls[0]!.signal.aborted).toBe(true);
    expect([state().phase, state().query, state().response]).toEqual(["idle", "", null]);
    calls[0]!.answer(response());
    await settle();
    expect(state().phase).toBe("idle");
  });

  it("tells its listeners", async () => {
    const { controller } = setup();
    const listener = vi.fn();
    const stop = controller.subscribe(listener);
    controller.select(5);
    stop();
    controller.select(6);
    expect(listener).toHaveBeenCalledTimes(1);
    expect(controller.getState().selectedId).toBe(6);
  });
});
