"use client";

import { useEffect, useRef, type ReactNode } from "react";
import type { SearchResponse, SearchResult } from "@/lib/api/types";
import { capitalize, formatDistance, placeTitle } from "@/lib/format";
import { directionsLink, phoneLinks, webLink } from "@/lib/links";
import { checkNote, matches, oldListing, otherAttributes } from "@/lib/understood";
import { Glass } from "./glass";
import { useLanguage } from "./language";

type Props = {
  place: SearchResult;
  response: SearchResponse;
  isSelected: boolean;
  onSelect: (id: number) => void;
};

export function ResultRow({ place, response, isSelected, onSelect }: Props) {
  const { language, t } = useLanguage();
  const row = useRef<HTMLLIElement>(null);

  useEffect(() => {
    if (isSelected) row.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [isSelected]);

  const title = placeTitle(place, language);
  const { yes, no } = matches(place, response, language);
  const also = otherAttributes(place, response, language);
  const site = webLink(place.website);
  const note = checkNote(place, response, language);
  const isUnnamed = title === capitalize(t.categories[place.category], language);

  return (
    <li
      ref={row}
      data-selected={isSelected}
      className="scroll-below-map relative flex gap-3 border-b border-rule px-4 pt-3 pb-1 data-[selected=true]:bg-surface data-[selected=true]:shadow-[inset_4px_0_0_var(--tea)]"
    >
      <Glass status={place.open_status} className="h-11 shrink-0" />
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-3">
          <h3 className="min-w-0 font-sign text-[1.75rem] leading-[1.05] font-bold wrap-anywhere">
            {/* The button covers the row, and the links below lie on top of it. */}
            <button
              type="button"
              aria-pressed={isSelected}
              onClick={() => onSelect(place.id)}
              className="text-left before:absolute before:inset-0"
            >
              {title}
            </button>
          </h3>
          <p className="shrink-0 font-semibold">
            {formatDistance(place.distance_m, language)}
          </p>
        </div>

        <p className="mt-1">
          {!isUnnamed && <>{capitalize(t.categories[place.category], language)}, </>}
          <span className={place.open_status === "open" ? "font-semibold" : "text-muted"}>
            {t.status[place.open_status]}
          </span>
        </p>
        {place.address && <p className="text-muted wrap-anywhere">{place.address}</p>}
        {note && <p className={place.confirmed ? "" : "text-muted"}>{note}</p>}

        {yes.length > 0 && (
          <p className="mt-1">
            <span className="text-muted">{t.results.why}</span> {yes.join(", ")}
          </p>
        )}
        {no.length > 0 && <p className="font-medium">{capitalize(no.join(", "), language)}</p>}
        {also.length > 0 && (
          <p>
            <span className="text-muted">{t.results.also}</span> {also.join(", ")}
          </p>
        )}
        {place.sources.map((source) => {
          const link = webLink(source.source_url);
          return (
            <p key={source.attribute} className="flex flex-wrap items-center gap-x-2">
              <span>
                {capitalize(t.attributes[source.attribute][place.attributes[source.attribute] ? "yes" : "no"], language)}
                {oldListing(source) && `: ${t.results.oldListing}`}
              </span>
              {link && <OutsideLink href={link.href}>{t.results.source}</OutsideLink>}
            </p>
          );
        })}

        <div className="flex flex-wrap gap-x-5">
          <OutsideLink href={directionsLink(place)} context={title} isMain>
            {t.results.directions}
          </OutsideLink>
          {phoneLinks(place.phone).map(({ href, label }) => (
            <a key={href} href={href} aria-label={`${t.results.call}: ${label}`} className={link}>
              {label}
            </a>
          ))}
          {site && (
            <OutsideLink href={site.href} context={title}>
              {site.label}
            </OutsideLink>
          )}
        </div>
      </div>
    </li>
  );
}

const link =
  "relative inline-flex min-h-11 min-w-11 max-w-full items-center underline decoration-control underline-offset-4 hover:decoration-ink";

function OutsideLink({
  href,
  context,
  isMain = false,
  children,
}: {
  href: string;
  context?: string;
  isMain?: boolean;
  children: ReactNode;
}) {
  const { t } = useLanguage();
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={`${link} ${isMain ? "font-semibold text-tea" : ""}`}
    >
      <span className="truncate">{children}</span>
      <span className="sr-only">
        {context && ` ${context}`} ({t.results.newTab})
      </span>
    </a>
  );
}
