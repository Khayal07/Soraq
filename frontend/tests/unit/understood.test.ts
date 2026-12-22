import { describe, expect, it } from "vitest";
import {
  allUnconfirmed,
  checkNote,
  chips,
  emptyText,
  matches,
  notices,
  oldListing,
  otherAttributes,
} from "@/lib/understood";
import { dictionaries, languages, type Language } from "@/lib/i18n";
import { place, plain, response } from "./sample";

const labels = (items: { label: string }[]) => plain(items.map((item) => item.label));

describe("chips", () => {
  it("shows what was applied", () => {
    const answer = response({
      filters: { categories: ["cafe"], attributes: ["wifi", "quiet"], open_now: true },
      applied: { categories: ["cafe"], attributes: ["wifi"], open_now: true, radius_m: 1500 },
    });
    expect(labels(chips(answer, "az"))).toEqual(["kafe", "1,5 km", "indi açıq", "Wi-Fi", "sakit"]);
    expect(labels(chips(answer, "en"))).toEqual(["cafe", "1.5 km", "open now", "Wi-Fi", "quiet"]);
  });

  it("shows a name", () => {
    const answer = response({ applied: { name_query: "Malacannes" } });
    expect(labels(chips(answer, "az"))).toEqual(["“Malacannes”", "1 km"]);
  });

  it("says all of Baku instead of a radius", () => {
    const answer = response({
      applied: { name_query: "Kendci", radius_m: null, radius_expanded: true, whole_city: true },
    });
    expect(labels(chips(answer, "az"))).toEqual(["“Kendci”", "bütün Bakı"]);
    expect(labels(chips(answer, "ru"))).toEqual(["«Kendci»", "весь Баку"]);
    expect(labels(chips(answer, "en"))).toEqual(["“Kendci”", "all of Baku"]);
  });

  it("doesn't say hookah twice", () => {
    const answer = response({
      filters: { categories: ["hookah_lounge"], attributes: ["hookah"] },
      applied: { categories: ["hookah_lounge"], attributes: ["hookah"] },
    });
    expect(labels(chips(answer, "en"))).toEqual(["hookah lounge", "1 km"]);
  });
});

describe("notices", () => {
  it("has none for a plain search", () => {
    expect(plain(notices(response(), "az"))).toEqual([]);
  });

  it("says that the radius was widened, and why", () => {
    const few = response({ applied: { radius_m: 3000, radius_expanded: true } });
    expect(plain(notices(few, "az"))).toEqual(["Yaxında az yer var idi, 3 km-ə qədər axtardıq"]);
    const named = response({
      applied: { radius_m: 10_000, radius_expanded: true, name_query: "KFC" },
    });
    expect(plain(notices(named, "az"))).toEqual(["Yaxında tapmadıq, 10 km-ə qədər axtardıq"]);
  });

  it("says that all of Baku was searched", () => {
    const answer = response({
      applied: { radius_m: null, radius_expanded: true, whole_city: true, name_query: "Kendci" },
    });
    expect(plain(notices(answer, "az"))).toEqual(["Yaxında tapmadıq, bütün Bakıda axtardıq"]);
    expect(plain(notices(answer, "en"))).toEqual(["Nothing nearby, so we searched all of Baku"]);
  });

  it("leaves the radius out when nothing was found: the empty text covers it", () => {
    const answer = response({
      applied: { radius_m: null, radius_expanded: true, whole_city: true, name_query: "X" },
      results: [],
    });
    expect(plain(notices(answer, "az"))).toEqual([]);
  });

  it("names the attributes without data", () => {
    const answer = response({
      not_applied: [
        { attribute: "quiet", reason: "no data yet" },
        { attribute: "cheap", reason: "no data yet" },
      ],
    });
    expect(plain(notices(answer, "az"))).toEqual(["“sakit”, “ucuz”: bu barədə hələ məlumatımız yoxdur"]);
  });
});

describe("emptyText", () => {
  const title = (changes: Parameters<typeof response>[0]) =>
    plain(emptyText(response({ results: [], ...changes }), "en").title);
  const wholeCity = { radius_m: null, radius_expanded: true, whole_city: true, name_query: "X" };

  it("has its own text for all of Baku", () => {
    expect(title({ applied: wholeCity })).toBe("No place in Baku has this name in our data");
    expect(title({ applied: { ...wholeCity, open_now: true } })).toBe(
      "Nothing with this name is open now in Baku",
    );
  });

  it("knows a distance that the person gave", () => {
    const stated = { filters: { radius_m: 5000 }, applied: { radius_m: 5000 } };
    expect(title(stated)).toBe("Nothing found within 5 km");
  });

  it("knows open now and everything else", () => {
    expect(title({ applied: { radius_m: 10_000, open_now: true } })).toBe(
      "Nothing open found within 10 km",
    );
    expect(title({ applied: { radius_m: 10_000 } })).toBe("Nothing found within 10 km");
  });
});

describe("matches", () => {
  const answer = response({
    applied: { categories: ["restaurant"], attributes: ["wifi", "desserts"], open_now: true },
  });

  it("lists what fits and, honestly, what doesn't", () => {
    const result = place({
      category: "restaurant",
      attributes: { wifi: false, desserts: true, late_night: true },
      open_status: "open",
    });
    expect(matches(result, answer, "en")).toEqual({
      yes: ["desserts"],
      no: ["no Wi-Fi"],
    });
    expect(otherAttributes(result, answer, "en")).toEqual(["open after midnight"]);
  });

  it("doesn't claim what is unknown", () => {
    const result = place({ category: "restaurant", attributes: {}, open_status: "unknown" });
    expect(matches(result, answer, "en")).toEqual({ yes: [], no: [] });
  });

  it("doesn't list a known false that nobody asked for", () => {
    const result = place({ attributes: { outdoor_seating: false } });
    expect(otherAttributes(result, answer, "en")).toEqual([]);
    expect(matches(result, answer, "en").no).toEqual([]);
  });

  it("says that a restaurant has hookah when a lounge was asked for", () => {
    const hookah = response({
      applied: { categories: ["hookah_lounge"], attributes: ["hookah"] },
    });
    const result = place({ category: "restaurant", attributes: { hookah: true } });
    expect(matches(result, hookah, "az").yes).toEqual(["qəlyan"]);
  });

  it("doesn't repeat the category, the status or the name, which the card already shows", () => {
    const plain = response({
      applied: { categories: ["chayxana"], open_now: true, name_query: "Çay Evi" },
    });
    expect(matches(place({ open_status: "open" }), plain, "en")).toEqual({ yes: [], no: [] });
  });

  it("ignores attributes this version doesn't know", () => {
    const result = place({ attributes: { rooftop: true } as never });
    expect(otherAttributes(result, answer, "en")).toEqual([]);
  });
});

it("low and medium confidence are an old listing, high is not", () => {
  const source = { attribute: "hookah", source_url: "https://a.az" } as const;
  expect(
    (["low", "medium", "high"] as const).map((confidence) => oldListing({ ...source, confidence })),
  ).toEqual([true, true, false]);
});

describe("whether a place was checked", () => {
  const edited = place({ id: 1 });
  const unconfirmed = place({ id: 2, confirmed: false, confirmed_at: null, confirmed_by: null });
  const checked = place({ id: 3, confirmed_at: "2026-12-20", confirmed_by: "hand_check" });

  it("is on the card in a mixed list", () => {
    const mixed = response({ results: [edited, unconfirmed, checked] });
    const texts = (language: Language) => mixed.results.map((item) => checkNote(item, mixed, language));

    expect(allUnconfirmed(mixed)).toBe(false);
    expect(plain(texts("az"))).toEqual([null, "Son vaxtlar yoxlanmayıb", "Yoxlanılıb: dekabr 2026"]);
    expect(plain(texts("ru"))).toEqual([null, "Давно не проверяли", "Проверено: декабрь 2026"]);
    expect(plain(texts("en"))).toEqual([null, "Not checked recently", "Checked: December 2026"]);
  });

  it("is said once if it is true for the whole list", () => {
    const all = response({ results: [unconfirmed, { ...unconfirmed, id: 4 }] });

    expect(allUnconfirmed(all)).toBe(true);
    expect(all.results.map((item) => checkNote(item, all, "az"))).toEqual([null, null]);
  });

  it("is not said about an empty list", () => {
    expect(allUnconfirmed(response({ results: [] }))).toBe(false);
  });

  it("speaks of one place in the singular", () => {
    const text = (count: number) => languages.map((item) => dictionaries[item].checks.allUnconfirmed(count));

    expect(text(1)).toEqual([
      "Bu yer son vaxtlar yoxlanmayıb",
      "Это место давно не проверяли",
      "This place hasn't been checked recently",
    ]);
    expect(text(8)[0]).toBe("Bu yerlər son vaxtlar yoxlanmayıb");
  });
});
