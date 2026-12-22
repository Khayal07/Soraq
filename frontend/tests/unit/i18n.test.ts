import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { dictionaries, languages, readLanguage } from "@/lib/i18n";

/** Every path to a text, with its type: {"error.api.title": "string", ...} */
function shape(value: unknown, path = ""): Record<string, string> {
  if (Array.isArray(value)) return { [path]: `list of ${value.length}` };
  if (typeof value !== "object" || value === null) return { [path]: typeof value };
  return Object.assign(
    {},
    ...Object.entries(value).map(([key, item]) => shape(item, path ? `${path}.${key}` : key)),
  );
}

/** Every text in a dictionary. Functions are called with sample values. */
function texts(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (typeof value === "function") return [String(value("3", "4"))];
  return Object.values(value as object).flatMap(texts);
}

const normalize = (text: string) =>
  text
    .replaceAll("İ", "i")
    .toLowerCase()
    .replace(/[çəğıöşü]/g, (letter) => "cegiosu"["çəğıöşü".indexOf(letter)]!);

describe("dictionaries", () => {
  it.each(languages)("%s has the same keys as az", (language) => {
    expect(shape(dictionaries[language])).toEqual(shape(dictionaries.az));
  });

  it.each(languages)("%s has no empty text", (language) => {
    expect(texts(dictionaries[language]).filter((text) => !text.trim())).toEqual([]);
  });

  it("never assumes that it is evening", () => {
    const all = languages.flatMap((language) => texts(dictionaries[language])).join("\n");
    expect(all).not.toMatch(/tonight|evening|axşam|bu gecə|вечер|сегодня ночью/i);
    expect(dictionaries.az.search.placeholder).toBe("Nə axtarırsan?");
  });

  it("counts places the Russian way", () => {
    const { count } = dictionaries.ru.results;
    expect([1, 2, 5, 11, 21].map((number) => count(number))).toEqual([
      "1 место",
      "2 места",
      "5 мест",
      "11 мест",
      "21 место",
    ]);
  });

  it("has example queries that are not from the holdout set", () => {
    const cases = readFileSync("../eval/parser_cases.jsonl", "utf-8").trim().split("\n");
    const holdout = cases
      .map((line) => JSON.parse(line) as { query: string; source: string })
      .filter((item) => item.source === "holdout");
    expect(holdout.length).toBe(10);
    // The same words as HOLDOUT_ONLY_WORDS in backend/tests/test_parser_eval.py
    const words =
      /\b(?:domino|sahmat|napoleon|napaleon|semimi|aesthetic|aestetic|sevgili|ders|qrup|neferik)/;
    for (const language of languages) {
      for (const example of dictionaries[language].examples) {
        expect(holdout.map((item) => normalize(item.query))).not.toContain(normalize(example));
        expect(normalize(example)).not.toMatch(words);
      }
    }
  });
});

it("uses the reviewed Azerbaijani words", () => {
  const { categories, attributes, location } = dictionaries.az;
  expect(categories.coffee_shop).toBe("kofe şop");
  expect(attributes.group_friendly).toEqual({ yes: "böyük qrup üçün", no: "böyük qrup üçün deyil" });
  expect(attributes.family_friendly).toEqual({ yes: "ailəvi", no: "ailəvi deyil" });
  expect(dictionaries.az.notUnderstood.hint).toBe("Məsələn, belə yaz:");
  expect(location.waiting).toBe("Brauzer yerin üçün icazə istəyir…");
});

describe("readLanguage", () => {
  it("falls back to Azerbaijani", () => {
    expect([undefined, "", "de", "ru", "en", "az"].map(readLanguage)).toEqual([
      "az", "az", "az", "ru", "en", "az",
    ]);
  });
});
