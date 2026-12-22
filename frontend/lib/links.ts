import type { Coordinates } from "./baku";

/** Names, sites and phones come from open data, where anybody can write anything. */

export type Link = { href: string; label: string };

const HAS_SCHEME = /^https?:\/\//i;
const BARE_DOMAIN = /^[a-z0-9-]+(\.[a-z0-9-]+)+([/?#]\S*)?$/i;
const SOCIAL: [RegExp, string][] = [
  [/(^|\.)(facebook|fb)\.com$/, "Facebook"],
  [/(^|\.)instagram\.com$/, "Instagram"],
];
const PHONE = /^[\d\s().+-]+$/;

/**
 * A safe http(s) link, or null. "www.a.az" becomes "https://www.a.az". A page on Facebook or
 * Instagram is called that, because it isn't the place's own site.
 */
export function webLink(raw: string | null): Link | null {
  const text = (raw ?? "").split(";")[0]!.trim();
  if (!HAS_SCHEME.test(text) && !BARE_DOMAIN.test(text)) return null;
  let url: URL;
  try {
    url = new URL(HAS_SCHEME.test(text) ? text : `https://${text}`);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") return null;
  if (url.username || url.password) return null;
  const social = SOCIAL.find(([host]) => host.test(url.hostname));
  if (social) return { href: url.href, label: social[1] };
  const path = url.pathname.replace(/\/$/, "");
  return { href: url.href, label: url.hostname.replace(/^www\./, "") + path };
}

/** One tel: link per number. A field often has several, separated by ";", "," or just a space. */
export function phoneLinks(raw: string | null): Link[] {
  return (raw ?? "")
    .replace(/(\d{7})\s+(?=[+0]\d{6})/g, "$1;")
    .split(/[;,/]/)
    .map((part) => part.trim())
    .filter((part) => PHONE.test(part))
    .map((label) => ({
      href: `tel:${label.includes("+") ? "+" : ""}${label.replace(/\D/g, "")}`,
      label,
    }))
    .filter(({ href }) => /^tel:\+?\d{3,15}$/.test(href));
}

/** Opens the maps app on phones and the site elsewhere. The person's position is not included. */
export function directionsLink({ lat, lng }: Coordinates): string {
  const parameters = new URLSearchParams({ api: "1", destination: `${lat},${lng}` });
  return `https://www.google.com/maps/dir/?${parameters}`;
}
