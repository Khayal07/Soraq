"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { searchPlaces } from "@/lib/api/search";
import type { SearchResult } from "@/lib/api/types";
import type { Coordinates } from "@/lib/baku";
import { locate, mayLocate } from "@/lib/geolocation";
import type { Language } from "@/lib/i18n";
import { SearchController } from "@/lib/search-controller";
import { LanguageProvider, LanguageSwitch, useLanguage } from "./language";
import { MapPanel } from "./map-panel";
import { PointLine } from "./point-line";
import { Results } from "./results";
import { SearchForm } from "./search-form";

const NO_PLACES: SearchResult[] = [];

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

  // The URL is the only source here. The initialQuery prop can change late, when Next.js has
  // fetched the page again after "back", and would then restart a search that is already over.
  useEffect(() => {
    const urlQuery = () => new URLSearchParams(window.location.search).get("q") ?? "";
    function goBack() {
      setText(urlQuery());
      controller.open(urlQuery());
    }
    controller.open(urlQuery());
    window.addEventListener("popstate", goBack);
    return () => {
      window.removeEventListener("popstate", goBack);
      controller.dispose();
    };
  }, [controller]);

  const select = (id: number) => controller.select(id);
  const pick = (point: Coordinates) => controller.pick(point);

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
      <header className="space-y-1 px-4 pt-1 [grid-area:head]">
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
      <main id="results" tabIndex={-1} className="flex flex-col outline-none [grid-area:list]">
        <h2 className="sr-only">{t.results.title}</h2>
        <div className="flex-1">
          <Results state={state} onSelect={select} onSearch={search} />
        </div>
        <footer className="flex flex-wrap gap-x-5 px-4 py-4 text-sm text-muted">
          <a
            href="https://www.openstreetmap.org/copyright"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center underline underline-offset-4"
          >
            © OpenStreetMap contributors
          </a>
          <Link
            href="/credits"
            target="_blank"
            rel="noopener noreferrer"
            prefetch={false}
            className="inline-flex min-h-11 items-center underline underline-offset-4"
          >
            {t.credits.link}
          </Link>
        </footer>
      </main>
      {/* After the list, so that a keyboard reaches the places before 20 markers. */}
      <MapPanel
        places={state.response?.results ?? NO_PLACES}
        point={state.point}
        selectedId={state.selectedId}
        onSelect={select}
        onPick={pick}
      />
    </div>
  );
}
