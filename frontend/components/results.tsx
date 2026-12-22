"use client";

import type { ReactNode } from "react";
import { RESULT_LIMIT } from "@/lib/api/types";
import type { SearchState } from "@/lib/search-controller";
import { allUnconfirmed, chips, emptyText, notices } from "@/lib/understood";
import { useLanguage } from "./language";
import { ResultRow } from "./result-row";

type Props = {
  state: SearchState;
  onSelect: (id: number) => void;
  onSearch: (query: string) => void;
};

const NOTE_ID = "unconfirmed";

/** Everything below the search box: examples, progress, problems or places. */
export function Results({ state, onSelect, onSearch }: Props) {
  const { language, t } = useLanguage();
  const { phase, query, response, error, slow, selectedId } = state;

  if (phase === "error" && error) {
    const { title, hint } = t.errors[error];
    return (
      <Message title={title} hint={hint} isAlert>
        {error !== "invalid" && (
          <button
            type="button"
            onClick={() => onSearch(query)}
            className="mt-4 min-h-11 rounded-lg bg-tea px-5 font-semibold text-on-tea"
          >
            {t.retry}
          </button>
        )}
      </Message>
    );
  }
  if (!response) {
    if (phase === "idle") {
      return (
        <>
          <Examples title={t.examplesTitle} onSearch={onSearch} />
          <p className="px-4 text-muted">{t.point.hint}</p>
        </>
      );
    }
    if (phase === "locating") return null; // the line about the search point says what is going on
    return <Loading isSlow={slow} />;
  }
  if (!response.applied) {
    const reason = response.not_searched === "not_understood" ? t.notUnderstood : t.unsupported;
    return (
      <Message {...reason}>
        <Examples onSearch={onSearch} />
      </Message>
    );
  }

  const { results } = response;
  const empty = results.length === 0 ? emptyText(response, language) : null;
  const isUnconfirmed = allUnconfirmed(response);
  const count = results.length < RESULT_LIMIT ? t.results.count : t.results.first;
  return (
    <div aria-busy={phase === "loading"} className="aria-busy:opacity-60">
      <div className="space-y-1.5 px-4 pt-3 pb-2">
        <h3 className="sr-only">{t.chips.title}</h3>
        <ul className="flex flex-wrap gap-2">
          {chips(response, language).map(({ key, label }) => (
            <li key={key} className="rounded-md border border-control px-2.5 py-0.5 font-medium">
              {label}
            </li>
          ))}
        </ul>
        {notices(response, language).map((notice) => (
          <p key={notice}>{notice}</p>
        ))}
      </div>
      {empty ? (
        <Message {...empty} />
      ) : (
        <>
          {/* The note is part of the status, so a screen reader says it together with the count. */}
          <div role="status" className="border-b border-rule px-4 pb-2 text-muted">
            <p>{count(results.length)}</p>
            {isUnconfirmed && <p id={NOTE_ID}>{t.checks.allUnconfirmed(results.length)}</p>}
          </div>
          <ol aria-describedby={isUnconfirmed ? NOTE_ID : undefined}>
            {results.map((place) => (
              <ResultRow
                key={place.id}
                place={place}
                response={response}
                isSelected={place.id === selectedId}
                onSelect={onSelect}
              />
            ))}
          </ol>
        </>
      )}
    </div>
  );
}

function Message({
  title,
  hint,
  isAlert = false,
  children,
}: {
  title: string;
  hint: string;
  isAlert?: boolean;
  children?: ReactNode;
}) {
  return (
    <div className="px-4 py-5">
      <div role={isAlert ? "alert" : "status"}>
        <p className="font-sign text-[1.75rem] leading-tight font-bold">{title}</p>
        <p className="mt-1">{hint}</p>
      </div>
      {children}
    </div>
  );
}

function Examples({ title, onSearch }: { title?: string; onSearch: (query: string) => void }) {
  const { t } = useLanguage();
  return (
    <div className={title ? "px-4 py-5" : "mt-2"}>
      {title && <p className="text-muted">{title}</p>}
      <ul>
        {t.examples.map((example) => (
          <li key={example}>
            <button
              type="button"
              onClick={() => onSearch(example)}
              className="min-h-11 py-1 text-left font-sign text-[1.625rem] leading-tight font-semibold underline decoration-control decoration-1 underline-offset-4 hover:decoration-tea hover:decoration-2"
            >
              {example}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Loading({ isSlow }: { isSlow: boolean }) {
  const { t } = useLanguage();
  return (
    <div className="flex items-center gap-3 px-4 py-6">
      <span aria-hidden="true" className="h-8 w-2 overflow-hidden rounded-full bg-rule">
        <span className="pour block h-full bg-tea" />
      </span>
      <p role="status">{isSlow ? t.slow : t.loading}</p>
    </div>
  );
}
