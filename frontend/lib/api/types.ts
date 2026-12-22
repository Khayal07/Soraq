import type { components } from "./schema";

type Schemas = components["schemas"];

export type Category = Schemas["Category"];
export type Attribute = Schemas["Attribute"];
export type OpenStatus = Schemas["SearchResult"]["open_status"];
export type FactSource = Schemas["FactSource"];
export type SearchRequest = Schemas["SearchRequest"];
/** The API sends known values only. */
export type SearchResult = Omit<Schemas["SearchResult"], "attributes"> & {
  attributes: Partial<Record<Attribute, boolean>>;
};
export type SearchResponse = Omit<Schemas["SearchResponse"], "results"> & {
  results: SearchResult[];
};

/** Why a search has no answer. `invalid`: the request itself, the rest: the connection. */
export type SearchErrorCode = "invalid" | "unreachable" | "timeout";

export const MAX_QUERY_LENGTH = 300;
export const RESULT_LIMIT = 20;
