import type { OpenStatus } from "@/lib/api/types";

const GLASS =
  "M5 4H19C19 9.5 15.6 11.5 15.6 15.5C15.6 19 20.5 20.5 20.5 26C20.5 30.5 17 32.5 12 32.5C7 32.5 3.5 30.5 3.5 26C3.5 20.5 8.4 19 8.4 15.5C8.4 11.5 5 9.5 5 4Z";
const TEA =
  "M5.9 8H18.1C17 11 15.6 12.5 15.6 15.5C15.6 19 20.5 20.5 20.5 26C20.5 30.5 17 32.5 12 32.5C7 32.5 3.5 30.5 3.5 26C3.5 20.5 8.4 19 8.4 15.5C8.4 12.5 7 11 5.9 8Z";

/**
 * An armudu, the tea glass of Baku. The tea says whether the place is open:
 * full of tea is open, plain tinted glass means that nobody knows the hours (most places),
 * and an empty glass covered with its saucer is closed.
 */
export function Glass({
  status,
  isSelected = false,
  className,
}: {
  status: OpenStatus;
  isSelected?: boolean;
  className?: string;
}) {
  return (
    <svg viewBox="-3 -1 30 39" aria-hidden="true" className={className}>
      {isSelected && (
        <ellipse cx="12" cy="33.6" rx="13" ry="3.4" fill="var(--tea)" stroke="var(--halo)" strokeWidth="1.5" />
      )}
      <path d={GLASS} fill="none" stroke="var(--halo)" strokeWidth="5" strokeLinejoin="round" />
      <path
        d={GLASS}
        fill={status === "unknown" ? "var(--glass)" : "var(--surface)"}
        stroke="var(--ink)"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      {status === "open" && <path d={TEA} fill="var(--tea)" />}
      {status === "open" && (
        <path d={GLASS} fill="none" stroke="var(--ink)" strokeWidth="1.8" strokeLinejoin="round" />
      )}
      {status === "closed" && (
        <path d="M1.5 2.6H22.5" stroke="var(--ink)" strokeWidth="3.4" strokeLinecap="round" />
      )}
    </svg>
  );
}

/** Where the search starts from: a ring with a dot, unlike any glass. */
export function PointMark() {
  return (
    <svg viewBox="0 0 28 28" aria-hidden="true" data-testid="point" className="size-7">
      <circle cx="14" cy="14" r="10" fill="var(--surface)" stroke="var(--halo)" strokeWidth="7" />
      <circle cx="14" cy="14" r="10" fill="var(--surface)" stroke="var(--ink)" strokeWidth="3" />
      <circle cx="14" cy="14" r="4" fill="var(--ink)" />
    </svg>
  );
}
