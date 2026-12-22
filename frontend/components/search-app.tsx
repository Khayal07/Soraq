"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { searchPlaces } from "@/lib/api/search";
import { locate, mayLocate } from "@/lib/geolocation";
import type { Language } from "@/lib/i18n";
import { SearchController } from "@/lib/search-controller";
import { LanguageProvider, LanguageSwitch, useLanguage } from "./language";
import { PointLine } from "./point-line";
import { Results } from "./results";
import { SearchForm } from "./search-form";

type Props = { initialLanguage: Language; initialQuery: string };

export function SearchApp({ initialLanguage, initialQuery }: Props) {
  return (
    <LanguageProvider initial={initialLanguage}>
      <Search initialQuery={initialQuery} />
    </LanguageProvider>
  );
}

function createController(initialQuery: string): SearchController {
  return new SearchController(
    {
      search: searchPlaces,
      locate,
      mayLocate,
      push: (query) => window.history.pushState(null, "", `/?${new URLSearchParams({ q: query })}`),
    },
    initialQuery,
  );
}

function Search({ initialQuery }: { initialQuery: string }) {
  const { t } = useLanguage();
  const [controller] = useState(() => createController(initialQuery));
  const state = useSyncExternalStore(
    controller.subscribe,
    controller.getState,
    controller.getState,
  );
  const [text, setText] = useState(initialQuery);

  useEffect(() => {
    function readUrl() {
      const query = new URLSearchParams(window.location.search).get("q") ?? "";
      setText(query);
      controller.open(query);
    }
    controller.open(initialQuery);
    window.addEventListener("popstate", readUrl);
    return () => {
      window.removeEventListener("popstate", readUrl);
      controller.dispose();
    };
  }, [controller, initialQuery]);

  function search(query: string) {
    setText(query);
    controller.submit(query);
  }

  return (
    <div className="layout">
      <a
        href="#results"
        className="sr-only z-20 rounded-lg bg-ink p-3 text-ground focus:not-sr-only focus:absolute focus:top-2 focus:left-2"
      >
        {t.skipToResults}
      </a>
      <header className="space-y-2 px-4 pt-2 pb-3 [grid-area:head]">
        <div className="flex items-center justify-between">
          <h1 className="font-sign text-[2.25rem] leading-none font-extrabold">Soraq</h1>
          <LanguageSwitch />
        </div>
        <SearchForm text={text} isBlank={state.blank} onChange={setText} onSubmit={search} />
        <PointLine
          phase={state.phase}
          point={state.point}
          pointNotice={state.pointNotice}
          onUseDevice={() => void controller.useDevice()}
          onSkip={() => controller.skipLocation()}
        />
      </header>
      <div className="bg-rule [grid-area:map]" />
      <main id="results" tabIndex={-1} className="flex flex-col outline-none [grid-area:list]">
        <h2 className="sr-only">{t.results.title}</h2>
        <div className="flex-1">
          <Results state={state} onSelect={(id) => controller.select(id)} onSearch={search} />
        </div>
        <footer className="px-4 py-4 text-sm text-muted">
          <a
            href="https://www.openstreetmap.org/copyright"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center underline underline-offset-4"
          >
            © OpenStreetMap contributors
          </a>
        </footer>
      </main>
    </div>
  );
}
