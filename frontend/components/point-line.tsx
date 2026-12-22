"use client";

import type { SearchState } from "@/lib/search-controller";
import { useLanguage } from "./language";

type Props = Pick<SearchState, "phase" | "point" | "pointNotice"> & {
  onUseDevice: () => void;
  onSkip: () => void;
};

const textButton =
  "min-h-11 text-left font-semibold underline decoration-control underline-offset-4 hover:decoration-ink";

/** Where the search starts from, and how to change it. */
export function PointLine({ phase, point, pointNotice, onUseDevice, onSkip }: Props) {
  const { t } = useLanguage();
  return (
    <div className="text-[0.9375rem]">
      {phase === "locating" ? (
        <div className="flex flex-wrap items-center gap-x-4">
          <p role="status">{t.location.waiting}</p>
          <button type="button" onClick={onSkip} className={textButton}>
            {t.location.skip}
          </button>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-x-4">
          <p>
            <span className="text-muted">{t.point.label}</span> {t.point[point.source]}
          </p>
          {point.source !== "device" && (
            <button type="button" onClick={onUseDevice} className={textButton}>
              {t.point.useMine}
            </button>
          )}
        </div>
      )}
      <p role="status" className="font-medium text-tea empty:hidden">
        {pointNotice && phase !== "locating" ? t.location[pointNotice] : null}
      </p>
    </div>
  );
}
