import { describe, expect, it } from "vitest";
import { formatDistance, formatMonth, placeTitle } from "@/lib/format";
import { directionsLink, phoneLinks, webLink } from "@/lib/links";
import { isInBaku, FOUNTAIN_SQUARE } from "@/lib/baku";
import { place, plain } from "./sample";

describe("formatDistance", () => {
  it.each([
    [0, "0 m"],
    [264.4, "260 m"],
    [994, "990 m"],
    [996, "1 km"],
    [1260, "1,3 km"],
    [12_100, "12,1 km"],
    [10_000, "10 km"],
  ])("%d m in Azerbaijani", (meters, text) => {
    expect(plain(formatDistance(meters, "az"))).toBe(text);
  });

  it("keeps the number and the unit together", () => {
    expect(formatDistance(260, "az")).toBe("260\u00a0m");
  });

  it("uses the units and the decimal sign of the language", () => {
    expect(plain(formatDistance(1260, "ru"))).toBe("1,3 км");
    expect(plain(formatDistance(260, "ru"))).toBe("260 м");
    expect(plain(formatDistance(1260, "en"))).toBe("1.3 km");
  });
});

describe("placeTitle", () => {
  it("is the name on the sign, then a translation, then the category", () => {
    expect(placeTitle(place({ name: "Çay Evi", name_en: "Tea House" }), "en")).toBe("Çay Evi");
    expect(placeTitle(place({ name: null, name_ru: "Чайка", name_en: "Gull" }), "ru")).toBe("Чайка");
    expect(placeTitle(place({ name: null, name_ru: "Чайка" }), "az")).toBe("Чайка");
    expect(placeTitle(place({ name: null, category: "bar" }), "az")).toBe("Bar");
    expect(placeTitle(place({ name: "  ", category: "chayxana" }), "ru")).toBe("Чайхана");
  });

  it("capitalizes the Azerbaijani way", () => {
    expect(placeTitle(place({ name: null, category: "chayxana" }), "az")).toBe("Çayxana");
  });
});

describe("webLink", () => {
  it.each([
    ["https://beat.az/", "https://beat.az/", "beat.az"],
    ["HTTP://www.Beat.az", "http://www.beat.az/", "beat.az"],
    ["www.saffron.az", "https://www.saffron.az/", "saffron.az"],
    ["www.instagram.com/loccomatcha", "https://www.instagram.com/loccomatcha", "Instagram"],
    [" https://a.az; https://b.az", "https://a.az/", "a.az"],
  ])("accepts %s", (raw, href, label) => {
    expect(webLink(raw)).toEqual({ href, label });
  });

  it.each([
    null,
    "",
    "javascript:alert(1)",
    " JaVaScRiPt:alert(1)",
    "java\nscript:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "vbscript:x",
    "file:///etc/passwd",
    "mailto:a@b.az",
    "//evil.example",
    "https://user:pass@evil.example",
    "https://",
    "not a site",
    "<img src=x onerror=alert(1)>",
  ])("rejects %s", (raw) => {
    expect(webLink(raw)).toBeNull();
  });
});

describe("phoneLinks", () => {
  it("makes one link per number", () => {
    expect(phoneLinks("+994 12 598 86 86;+994 50 598 86 86")).toEqual([
      { href: "tel:+994125988686", label: "+994 12 598 86 86" },
      { href: "tel:+994505988686", label: "+994 50 598 86 86" },
    ]);
    expect(phoneLinks("+994 50 370 75 55, +994 55 875 02 22")).toHaveLength(2);
    expect(phoneLinks("(+99412) 431-07-43")[0]?.href).toBe("tel:+994124310743");
    expect(phoneLinks("0124989149")[0]?.href).toBe("tel:0124989149");
  });

  it("separates two numbers with only a space between them", () => {
    expect(phoneLinks("0125384727 0502273010").map(({ href }) => href)).toEqual([
      "tel:0125384727",
      "tel:0502273010",
    ]);
    expect(phoneLinks("+994125384727 +994502273010")).toHaveLength(2);
    expect(phoneLinks("+994 12 538 47 27")).toHaveLength(1);
    expect(phoneLinks("1234567890123456789")).toEqual([]); // no phone number is this long
  });

  it("drops what is not a number", () => {
    expect(phoneLinks(null)).toEqual([]);
    expect(phoneLinks("javascript:alert(1)")).toEqual([]);
    expect(phoneLinks("call us")).toEqual([]);
    expect(phoneLinks("+994501112233<script>")).toEqual([]);
  });
});

it("directionsLink has the place and not the person", () => {
  expect(directionsLink({ lat: 40.41383, lng: 49.95142 })).toBe(
    "https://www.google.com/maps/dir/?api=1&destination=40.41383%2C49.95142",
  );
});

describe("isInBaku", () => {
  it.each([
    ["Fountain Square", FOUNTAIN_SQUARE.lat, FOUNTAIN_SQUARE.lng, true],
    ["the airport", 40.4675, 50.0467, true],
    ["Xırdalan", 40.4486, 49.7556, true],
    ["Sumqayıt", 40.5897, 49.6686, false],
    ["Gəncə", 40.6828, 46.3606, false],
    ["London", 51.5, -0.12, false],
    ["the open sea", 40.1, 50.3, false],
  ])("%s", (_, lat, lng, expected) => {
    expect(isInBaku({ lat, lng })).toBe(expected);
  });
});

describe("formatMonth", () => {
  it.each([
    ["az", "2026-12-20", "dekabr 2026"],
    ["ru", "2026-05-01", "май 2026"],
    ["en", "2027-01-31", "January 2027"],
  ] as const)("%s", (language, date, text) => {
    expect(plain(formatMonth(date, language))).toBe(text);
  });
});

describe("social pages are not called a website", () => {
  it.each([
    ["https://www.facebook.com/750882911663694", "Facebook"],
    ["https://m.facebook.com/piartcafe/", "Facebook"],
    ["fb.com/x", "Facebook"],
    ["http://www.instagram.com/london_pub.baku/", "Instagram"],
    ["https://notfacebook.com/x", "notfacebook.com/x"],
    ["https://facebook.com.example.az", "facebook.com.example.az"],
  ])("%s", (raw, label) => {
    expect(webLink(raw)?.label).toBe(label);
  });
});
