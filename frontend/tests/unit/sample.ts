import type { SearchResponse, SearchResult } from "@/lib/api/types";

export function place(changes: Partial<SearchResult> = {}): SearchResult {
  return {
    id: 1,
    name: "Çay Evi",
    name_az: null,
    name_ru: null,
    name_en: null,
    category: "chayxana",
    lat: 40.372,
    lng: 49.837,
    address: null,
    opening_hours: null,
    phone: null,
    website: null,
    distance_m: 260,
    open_status: "unknown",
    attributes: {},
    score: 0.7,
    match_reasons: ["never shown"],
    sources: [],
    source: "osm",
    // Edited in OSM lately: the card says nothing about it
    confirmed: true,
    confirmed_at: "2026-03-01",
    confirmed_by: "osm_edit",
    ...changes,
  };
}

type Changes = {
  filters?: Partial<SearchResponse["filters"]>;
  applied?: Partial<NonNullable<SearchResponse["applied"]>>;
  not_applied?: SearchResponse["not_applied"];
  results?: SearchResult[];
};

export function response({ filters, applied, not_applied = [], results = [place()] }: Changes = {}): SearchResponse {
  return {
    query: "x",
    filters: {
      intent: "search",
      categories: [],
      attributes: [],
      radius_m: null,
      open_now: false,
      name_query: null,
      ...filters,
    },
    parser: "llm",
    not_searched: null,
    applied: {
      categories: [],
      radius_m: 1000,
      radius_expanded: false,
      whole_city: false,
      name_query: null,
      open_now: false,
      attributes: [],
      ...applied,
    },
    not_applied,
    message: null,
    results,
  };
}

export const unsupported: SearchResponse = {
  ...response(),
  filters: { ...response().filters, intent: "unsupported" },
  not_searched: "unsupported",
  applied: null,
  message: "never shown",
  results: [],
};

export const notUnderstood: SearchResponse = {
  ...unsupported,
  filters: response().filters,
  parser: "fallback",
  not_searched: "not_understood",
};

/** Distances have a non-breaking space before the unit. Compare them as plain text. */
export function plain<T>(value: T): T {
  return JSON.parse(JSON.stringify(value).replaceAll("\u00a0", " ")) as T;
}
