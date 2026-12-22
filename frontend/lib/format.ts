import type { SearchResult } from "./api/types";
import { dictionaries, type Language } from "./i18n";

const UNITS: Record<Language, { m: string; km: string; decimal: string }> = {
  az: { m: "m", km: "km", decimal: "," },
  ru: { m: "м", km: "км", decimal: "," },
  en: { m: "m", km: "km", decimal: "." },
};

/** "260 m", "1,3 km". The number and the unit never land on two lines. */
export function formatDistance(meters: number, language: Language): string {
  const { m, km, decimal } = UNITS[language];
  const rounded = Math.round(meters / 10) * 10;
  if (rounded < 1000) return `${rounded}\u00a0${m}`;
  const number = (meters / 1000).toFixed(1).replace(/\.0$/, "").replace(".", decimal);
  return `${number}\u00a0${km}`;
}

export function capitalize(text: string, language: Language): string {
  return text.charAt(0).toLocaleUpperCase(language) + text.slice(1);
}

/** "2026-12-20" becomes "dekabr 2026". The day would promise more than a check can. */
export function formatMonth(isoDate: string, language: Language): string {
  const [year, month] = isoDate.split("-");
  return `${dictionaries[language].months[Number(month) - 1]}\u00a0${year}`;
}

/** The name on the sign comes first. 122 places have no name at all. */
export function placeTitle(
  place: Pick<SearchResult, "name" | "name_az" | "name_ru" | "name_en" | "category">,
  language: Language,
): string {
  const names = [place.name, place[`name_${language}`], place.name_az, place.name_ru, place.name_en];
  const name = names.find((item) => item?.trim());
  return name ?? capitalize(dictionaries[language].categories[place.category], language);
}
