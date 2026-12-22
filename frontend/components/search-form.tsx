"use client";

import type { FormEvent } from "react";
import { MAX_QUERY_LENGTH } from "@/lib/api/types";
import { useLanguage } from "./language";

type Props = {
  text: string;
  isBlank: boolean;
  onChange: (text: string) => void;
  onSubmit: (text: string) => void;
};

export function SearchForm({ text, isBlank, onChange, onSubmit }: Props) {
  const { t } = useLanguage();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSubmit(text);
  }

  return (
    <form role="search" onSubmit={submit}>
      <div className="flex rounded-lg border-2 border-ink bg-surface focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-ink">
        <input
          type="search"
          name="q"
          value={text}
          onChange={(event) => onChange(event.target.value)}
          maxLength={MAX_QUERY_LENGTH}
          aria-label={t.search.label}
          aria-invalid={isBlank}
          aria-describedby={isBlank ? "blank-query" : undefined}
          placeholder={t.search.placeholder}
          autoComplete="off"
          enterKeyHint="search"
          className="h-13 min-w-0 flex-1 rounded-l-md bg-transparent px-3 font-sign text-[1.75rem] leading-none font-semibold outline-none placeholder:font-medium placeholder:text-muted [&::-webkit-search-cancel-button]:hidden"
        />
        <button
          type="submit"
          className="min-w-20 rounded-r-md bg-tea px-4 font-semibold text-on-tea"
        >
          {t.search.submit}
        </button>
      </div>
      {isBlank && (
        <p id="blank-query" role="alert" className="mt-2 font-medium text-tea">
          {t.blank}
        </p>
      )}
    </form>
  );
}
