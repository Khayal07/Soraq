"use client";

import { createContext, useContext, useState, type ReactNode } from "react";
import {
  dictionaries,
  LANGUAGE_COOKIE,
  languages,
  type Dictionary,
  type Language,
} from "@/lib/i18n";

const ONE_YEAR_S = 365 * 24 * 60 * 60;
const NAMES: Record<Language, string> = { az: "Azərbaycanca", ru: "Русский", en: "English" };

type Value = { language: Language; t: Dictionary; change: (language: Language) => void };

const LanguageContext = createContext<Value | null>(null);

export function LanguageProvider({
  initial,
  children,
}: {
  initial: Language;
  children: ReactNode;
}) {
  const [language, setLanguage] = useState(initial);

  function change(next: Language) {
    document.cookie = `${LANGUAGE_COOKIE}=${next}; path=/; max-age=${ONE_YEAR_S}; samesite=lax`;
    document.documentElement.lang = next;
    document.title = dictionaries[next].title;
    setLanguage(next);
  }

  return (
    <LanguageContext value={{ language, t: dictionaries[language], change }}>
      {children}
    </LanguageContext>
  );
}

export function useLanguage(): Value {
  const value = useContext(LanguageContext);
  if (!value) throw new Error("useLanguage needs a LanguageProvider");
  return value;
}

export function LanguageSwitch() {
  const { language, t, change } = useLanguage();
  return (
    <div role="group" aria-label={t.language} className="flex">
      {languages.map((item) => (
        <button
          key={item}
          type="button"
          lang={item}
          aria-label={`${item.toUpperCase()}, ${NAMES[item]}`}
          aria-pressed={item === language}
          onClick={() => change(item)}
          className="min-h-11 min-w-11 text-muted underline-offset-4 hover:text-ink aria-pressed:font-semibold aria-pressed:text-ink aria-pressed:underline aria-pressed:decoration-2"
        >
          {item.toUpperCase()}
        </button>
      ))}
    </div>
  );
}
