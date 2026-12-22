"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useLanguage } from "./language";

// The map code is large. The search box works before it arrives.
const ResultsMap = dynamic(() => import("./map"), { ssr: false, loading: MapLoading });

export function MapPanel(props: React.ComponentProps<typeof ResultsMap>) {
  const { t } = useLanguage();
  return (
    <section className="map-panel isolate overflow-hidden bg-rule">
      <ResultsMap {...props} />
      <p className="absolute right-0 bottom-0 z-10 bg-surface/90 px-1.5 py-0.5 text-[0.6875rem] leading-snug">
        <Credit href="https://openfreemap.org">OpenFreeMap</Credit>{" "}
        <Credit href="https://www.openmaptiles.org/">© OpenMapTiles</Credit> Data{" "}
        <Credit href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</Credit>{" "}
        <Link
          href="/credits"
          target="_blank"
          rel="noopener noreferrer"
          prefetch={false}
          className="hover:underline"
        >
          {t.credits.link}
        </Link>
      </p>
    </section>
  );
}

function Credit({ href, children }: { href: string; children: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="hover:underline">
      {children}
    </a>
  );
}

function MapLoading() {
  const { t } = useLanguage();
  return <p className="p-4">{t.map.loading}</p>;
}
