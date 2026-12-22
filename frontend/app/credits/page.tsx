import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { dictionaries } from "@/lib/i18n";
import { requestLanguage } from "@/lib/i18n/server";

/** The same sources as in DATA_LICENSES.md. The English lines are the ones the sources ask for. */
const CDLA = { name: "CDLA Permissive 2.0", href: "https://cdla.dev/permissive-2-0/" };
const CC0 = { name: "CC0 1.0", href: "https://creativecommons.org/publicdomain/zero/1.0/" };
const OVERTURE_SOURCES = [
  { name: "Meta", licence: CDLA },
  { name: "Microsoft", licence: CDLA },
  { name: "Uberall", licence: CDLA },
  { name: "AllThePlaces", licence: CC0 },
];
const METHOD = "https://github.com/Khayal07/Soraq/blob/main/DATA_LICENSES.md";

export async function generateMetadata(): Promise<Metadata> {
  return { title: `Soraq: ${dictionaries[await requestLanguage()].credits.title}` };
}

export default async function Credits() {
  const t = dictionaries[await requestLanguage()].credits;
  return (
    <main className="mx-auto max-w-2xl space-y-6 px-4 py-6">
      <Link href="/" className="inline-flex min-h-11 items-center underline underline-offset-4">
        {t.back}
      </Link>
      <h1 className="font-sign text-[2.25rem] leading-none font-extrabold">{t.title}</h1>
      <p>{t.intro}</p>

      <section className="space-y-2">
        <h2 className="font-sign text-[1.75rem] leading-tight font-bold">OpenStreetMap</h2>
        <p>{t.osm}</p>
        <p>
          <Source href="https://www.openstreetmap.org/copyright">
            © OpenStreetMap contributors
          </Source>
          . {t.licence}{" "}
          <Source href="https://opendatacommons.org/licenses/odbl/1-0/">
            Open Database License
          </Source>
          .
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="font-sign text-[1.75rem] leading-tight font-bold">Overture Maps</h2>
        <p>{t.overture}</p>
        <ul lang="en" className="list-disc space-y-1 pl-5">
          {OVERTURE_SOURCES.map(({ name, licence }) => (
            <li key={name}>
              Data from {name}. Available under <Source href={licence.href}>{licence.name}</Source>.
            </li>
          ))}
        </ul>
        <p>
          <Source href="https://overturemaps.org">Overture Maps Foundation, overturemaps.org</Source>
        </p>
      </section>

      <section className="space-y-2">
        <p>{t.hookah}</p>
        <p>
          {t.merged} <Source href={METHOD}>{t.method}</Source>.
        </p>
        <p>{t.mistakes}</p>
      </section>
    </main>
  );
}

function Source({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} className="underline decoration-control underline-offset-4 hover:decoration-ink">
      {children}
    </a>
  );
}
