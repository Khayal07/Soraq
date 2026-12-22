import type { Attribute, Category, OpenStatus, SearchErrorCode } from "../api/types";

type Message = { title: string; hint: string };

/** Every text of the interface. A missing category or attribute is a type error. */
export interface Dictionary {
  title: string;
  description: string;
  language: string;
  skipToResults: string;
  quoted: (text: string) => string;
  search: { label: string; placeholder: string; submit: string };
  examplesTitle: string;
  examples: string[];
  point: {
    label: string;
    default: string;
    device: string;
    map: string;
    useMine: string;
    hint: string;
  };
  location: {
    waiting: string;
    skip: string;
    denied: string;
    unavailable: string;
    outside: string;
    tapOutside: string;
  };
  chips: { title: string; openNow: string; wholeCity: string };
  notices: {
    widened: (distance: string) => string;
    widenedForName: (distance: string) => string;
    wholeCity: string;
    noData: (attributes: string) => string;
  };
  results: {
    title: string;
    count: (count: number) => string;
    first: (count: number) => string;
    why: string;
    also: string;
    directions: string;
    call: string;
    source: string;
    oldListing: string;
    newTab: string;
  };
  checks: {
    unconfirmed: string;
    allUnconfirmed: (count: number) => string;
    checked: (month: string) => string;
  };
  /** January first, as they stand before a year. */
  months: string[];
  status: Record<OpenStatus, string>;
  loading: string;
  slow: string;
  retry: string;
  empty: {
    wholeCity: Message;
    wholeCityOpenNow: Message;
    openNow: (distance: string) => string;
    openNowHint: string;
    nothing: (distance: string) => string;
    nothingHint: string;
    statedHint: string;
    statedForNameHint: string;
  };
  unsupported: Message;
  notUnderstood: Message;
  blank: string;
  errors: Record<SearchErrorCode, Message>;
  map: { label: string; loading: string; failed: string; zoomIn: string; zoomOut: string };
  credits: {
    link: string;
    title: string;
    back: string;
    intro: string;
    osm: string;
    overture: string;
    hookah: string;
    licence: string;
    merged: string;
    method: string;
    mistakes: string;
  };
  categories: Record<Category, string>;
  attributes: Record<Attribute, { yes: string; no: string }>;
}
