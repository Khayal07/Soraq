import type { Attribute, FactSource, SearchResponse, SearchResult } from "./api/types";
import { formatDistance, formatMonth } from "./format";
import { dictionaries, type Language } from "./i18n";

/** What the API understood and found, as short texts. Built from its fields, never its English. */

export type Chip = { key: string; label: string };

function wantedAttributes({ applied, filters }: SearchResponse): Attribute[] {
  // A hookah lounge has hookah, so one chip is enough.
  const implied = applied?.categories.includes("hookah_lounge");
  return filters.attributes.filter((item) => !(implied && item === "hookah"));
}

export function chips(response: SearchResponse, language: Language): Chip[] {
  const { applied } = response;
  if (!applied) return [];
  const t = dictionaries[language];
  const items: Chip[] = applied.categories.map((item) => ({ key: item, label: t.categories[item] }));
  if (applied.name_query) items.push({ key: "name", label: t.quoted(applied.name_query) });
  items.push(
    applied.radius_m === null
      ? { key: "area", label: t.chips.wholeCity }
      : { key: "area", label: formatDistance(applied.radius_m, language) },
  );
  if (applied.open_now) items.push({ key: "open_now", label: t.chips.openNow });
  for (const item of wantedAttributes(response)) {
    items.push({ key: item, label: t.attributes[item].yes });
  }
  return items;
}

export function notices(response: SearchResponse, language: Language): string[] {
  const { applied, not_applied, results } = response;
  const t = dictionaries[language].notices;
  const lines: string[] = [];
  if (applied?.radius_expanded && results.length > 0) {
    if (applied.radius_m === null) {
      lines.push(t.wholeCity);
    } else {
      const distance = formatDistance(applied.radius_m, language);
      lines.push(applied.name_query ? t.widenedForName(distance) : t.widened(distance));
    }
  }
  if (not_applied.length > 0) {
    const names = not_applied.map(({ attribute }) => {
      const { attributes, quoted } = dictionaries[language];
      return quoted(attributes[attribute].yes);
    });
    lines.push(t.noData(names.join(", ")));
  }
  return lines;
}

export function emptyText(
  { applied, filters }: SearchResponse,
  language: Language,
): { title: string; hint: string } {
  const t = dictionaries[language].empty;
  if (!applied || applied.radius_m === null) {
    return applied?.open_now ? t.wholeCityOpenNow : t.wholeCity;
  }
  const distance = formatDistance(applied.radius_m, language);
  if (applied.open_now) return { title: t.openNow(distance), hint: t.openNowHint };
  if (filters.radius_m === null) return { title: t.nothing(distance), hint: t.nothingHint };
  return {
    title: t.nothing(distance),
    hint: applied.name_query ? t.statedForNameHint : t.statedHint,
  };
}

/**
 * What is known about the requested attributes. The category, the status and the name are on the
 * card anyway, and an attribute that nobody knows about is not mentioned.
 */
export function matches(
  place: SearchResult,
  { applied }: SearchResponse,
  language: Language,
): { yes: string[]; no: string[] } {
  const t = dictionaries[language];
  const yes: string[] = [];
  const no: string[] = [];
  if (!applied) return { yes, no };
  for (const attribute of applied.attributes) {
    const known = place.attributes[attribute];
    if (known === undefined) continue;
    if (attribute === "hookah" && known && place.category === "hookah_lounge") continue;
    if (known) yes.push(t.attributes[attribute].yes);
    else no.push(t.attributes[attribute].no);
  }
  return { yes, no };
}

/** Good to know, although nobody asked. */
export function otherAttributes(
  place: SearchResult,
  { applied }: SearchResponse,
  language: Language,
): string[] {
  const texts = dictionaries[language].attributes;
  return (Object.keys(texts) as Attribute[])
    .filter((item) => place.attributes[item] && !applied?.attributes.includes(item))
    .filter((item) => !(item === "hookah" && place.category === "hookah_lounge"))
    .map((item) => texts[item].yes);
}

/** One note above the list instead of the same note on every card. */
export function allUnconfirmed({ results }: SearchResponse): boolean {
  return results.length > 0 && results.every(({ confirmed }) => !confirmed);
}

/**
 * Whether somebody checked that the place still exists. An edit in OpenStreetMap may be about
 * anything, so on its own it gives neither a warning nor a promise.
 */
export function checkNote(
  place: SearchResult,
  response: SearchResponse,
  language: Language,
): string | null {
  const t = dictionaries[language].checks;
  if (!place.confirmed) return allUnconfirmed(response) ? null : t.unconfirmed;
  if (place.confirmed_by !== "hand_check" || !place.confirmed_at) return null;
  return t.checked(formatMonth(place.confirmed_at, language));
}

export function oldListing({ confidence }: FactSource): boolean {
  return confidence !== "high";
}
