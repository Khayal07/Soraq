import { SearchError } from "./api/search";
import {
  MAX_QUERY_LENGTH,
  RESULT_LIMIT,
  type SearchErrorCode,
  type SearchRequest,
  type SearchResponse,
} from "./api/types";
import { FOUNTAIN_SQUARE, isInBaku, type Coordinates } from "./baku";
import { LocationError } from "./geolocation";

export const SLOW_AFTER_MS = 4000;

export type SearchPoint = Coordinates & { source: "default" | "device" | "map" };
export type PointNotice = "denied" | "unavailable" | "outside" | "tapOutside";

export type SearchState = {
  /** The query that was submitted, not the text in the box. */
  query: string;
  phase: "idle" | "locating" | "loading" | "done" | "error";
  slow: boolean;
  /** Submitted without any text. */
  blank: boolean;
  response: SearchResponse | null;
  error: SearchErrorCode | null;
  point: SearchPoint;
  pointNotice: PointNotice | null;
  selectedId: number | null;
};

type Dependencies = {
  search: (request: SearchRequest, signal: AbortSignal) => Promise<SearchResponse>;
  locate: () => Promise<Coordinates>;
  mayLocate: () => Promise<boolean>;
  /** Puts the query in the URL as a new page of the history. */
  push: (query: string) => void;
};

const DEFAULT_POINT: SearchPoint = { ...FOUNTAIN_SQUARE, source: "default" };

const initialState: SearchState = {
  query: "",
  phase: "idle",
  slow: false,
  blank: false,
  response: null,
  error: null,
  point: DEFAULT_POINT,
  pointNotice: null,
  selectedId: null,
};

/**
 * One search at a time. Every action that starts something gets a new number, and whatever comes
 * back for an older number is ignored: an old answer, an old failure, a late location.
 */
export class SearchController {
  #state = initialState;
  #listeners = new Set<() => void>();
  #run = 0;
  #request: AbortController | null = null;
  #slowTimer: ReturnType<typeof setTimeout> | undefined;
  #askedForLocation = false;

  constructor(
    private readonly dependencies: Dependencies,
    initialQuery = "",
  ) {
    // So that a link with a query doesn't show the start page first
    if (initialQuery) this.#state = { ...initialState, query: initialQuery, phase: "loading" };
  }

  subscribe = (listener: () => void): (() => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  getState = (): SearchState => this.#state;

  /** The person pressed the search button. The first time, this asks for the location. */
  submit(text: string): void {
    const query = text.trim();
    if (!query) {
      this.#set({ blank: true });
      return;
    }
    if (query !== this.#state.query) this.dependencies.push(query);
    void this.#start(query, true);
  }

  /** The page was opened, or the person went back. Never asks for the location. */
  open(text: string): void {
    const query = text.trim();
    if (query) {
      void this.#start(query, false);
      return;
    }
    this.#next();
    const { point, pointNotice } = this.#state;
    this.#set({ ...initialState, point, pointNotice });
  }

  /** Search now, without waiting for an answer to the location question. */
  skipLocation(): void {
    this.#askedForLocation = true;
    if (this.#state.query) {
      void this.#start(this.#state.query, false);
    } else {
      this.#next();
      this.#set({ phase: "idle" });
    }
  }

  /** The person asked for their own location. */
  async useDevice(): Promise<void> {
    const run = this.#next();
    if (!(await this.#locate(run))) return;
    if (this.#state.query) await this.#search(run);
    else this.#set({ phase: "idle" });
  }

  /** The person tapped the map. */
  pick(point: Coordinates): void {
    if (!isInBaku(point)) {
      this.#set({ pointNotice: "tapOutside" });
      return;
    }
    const run = this.#next();
    this.#set({ point: { ...point, source: "map" }, pointNotice: null, slow: false });
    if (this.#state.query) void this.#search(run);
    else this.#set({ phase: "idle" });
  }

  select(id: number | null): void {
    this.#set({ selectedId: id });
  }

  dispose(): void {
    this.#next();
  }

  async #start(query: string, ask: boolean): Promise<void> {
    const run = this.#next();
    const isSameQuestion = query === this.#state.query;
    this.#set({
      query,
      phase: "loading",
      slow: false,
      blank: false,
      error: null,
      response: isSameQuestion ? this.#state.response : null,
      selectedId: null,
    });
    if (query.length > MAX_QUERY_LENGTH) {
      this.#set({ phase: "error", error: "invalid" });
      return;
    }
    if (this.#state.point.source === "default" && !this.#askedForLocation) {
      const mayAsk = ask || (await this.dependencies.mayLocate());
      if (run !== this.#run) return;
      if (mayAsk && !(await this.#locate(run))) return;
    }
    await this.#search(run);
  }

  /** False if something newer has started meanwhile. */
  async #locate(run: number): Promise<boolean> {
    this.#askedForLocation = true;
    this.#set({ phase: "locating" });
    let point = DEFAULT_POINT;
    let pointNotice: PointNotice | null = null;
    try {
      const found = await this.dependencies.locate();
      if (isInBaku(found)) point = { ...found, source: "device" };
      else pointNotice = "outside";
    } catch (error) {
      pointNotice = error instanceof LocationError ? error.kind : "unavailable";
    }
    if (run !== this.#run) return false;
    this.#set({ point, pointNotice });
    return true;
  }

  async #search(run: number): Promise<void> {
    const request = new AbortController();
    this.#request = request;
    this.#set({ phase: "loading", error: null });
    this.#slowTimer = setTimeout(() => this.#set({ slow: true }), SLOW_AFTER_MS);
    const { query, point } = this.#state;
    let result: Partial<SearchState>;
    try {
      const response = await this.dependencies.search(
        { query, lat: point.lat, lng: point.lng, limit: RESULT_LIMIT },
        request.signal,
      );
      result = { phase: "done", response };
    } catch (error) {
      const code = error instanceof SearchError ? error.code : "unreachable";
      result = { phase: "error", error: code, response: null };
    }
    if (run !== this.#run) return;
    clearTimeout(this.#slowTimer);
    this.#set({ ...result, slow: false, selectedId: null });
  }

  /** Cancels what is running and returns the number of the new action. */
  #next(): number {
    this.#request?.abort();
    this.#request = null;
    clearTimeout(this.#slowTimer);
    return ++this.#run;
  }

  #set(changes: Partial<SearchState>): void {
    this.#state = { ...this.#state, ...changes };
    for (const listener of this.#listeners) listener();
  }
}
