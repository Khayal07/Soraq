import { az } from "./az";
import type { Dictionary } from "./dictionary";
import { en } from "./en";
import { ru } from "./ru";

export const languages = ["az", "ru", "en"] as const;
export type Language = (typeof languages)[number];
export type { Dictionary };

export const LANGUAGE_COOKIE = "language";
export const dictionaries: Record<Language, Dictionary> = { az, ru, en };

/** Azerbaijani unless the cookie names another language of the interface. */
export function readLanguage(cookie: string | undefined): Language {
  return languages.find((item) => item === cookie) ?? "az";
}
