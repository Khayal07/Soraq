import type { Locator, Page } from "@playwright/test";
import { expect, HOME, place, PLACES, response, test } from "./fixtures";
import { notUnderstood, unsupported } from "../unit/sample";

test("search with Enter, with the button and with an example", async ({ page, app, api }) => {
  await page.goto("/");
  expect(api.requests).toHaveLength(0);
  await expect(page.getByText("Nöqtəni dəyişmək üçün xəritəyə toxun")).toBeVisible();
  await expect(app.box).toHaveAttribute("placeholder", "Nə axtarırsan?");

  await app.box.fill("yaxında çayxana");
  await app.box.press("Enter");
  await expect(app.rows).toHaveCount(3);
  await expect(page).toHaveURL(/\?q=yax/);

  await app.search("bar");
  await expect.poll(() => api.requests.at(-1)?.query).toBe("bar");

  await page.goto("/");
  await page.getByRole("button", { name: "indi açıq bar" }).click();
  await expect(app.box).toHaveValue("indi açıq bar");
  await expect(app.rows).toHaveCount(3);
});

test("a row says everything that is known, and nothing that isn't", async ({ page, app, api }) => {
  api.answer = response({
    applied: { categories: ["hookah_lounge"], attributes: ["hookah", "wifi"] },
    results: [
      place({
        id: 7,
        name: null,
        category: "restaurant",
        distance_m: 1260,
        open_status: "unknown",
        address: "<b>Nizami</b> 12",
        phone: "+994 12 598 86 86;+994 50 598 86 86",
        website: "www.saffron.az",
        attributes: { hookah: true, wifi: false, desserts: true, quiet: false },
        sources: [{ attribute: "hookah", source_url: "https://example.com/list", confidence: "medium" }],
      }),
      place({ id: 8, name: "Pis Link", website: "javascript:alert(1)", phone: "javascript:alert(1)" }),
    ],
  });
  await page.goto("/?q=x");
  const row = app.rows.first();
  await expect(row.getByRole("heading")).toHaveText("Restoran");
  await expect(row).toContainText("1,3 km");
  await expect(row).toContainText("iş saatları bilinmir");
  await expect(row).toContainText("<b>Nizami</b> 12");
  await expect(row).toContainText("Wi-Fi yoxdur");
  await expect(row).toContainText("Həm də: desertlər");
  await expect(row).toContainText("köhnə siyahıya görə");
  await expect(row).not.toContainText("sakit");
  await expect(row).not.toContainText("never shown");
  await expect(row.getByRole("link", { name: /mənbə/ })).toHaveAttribute("href", "https://example.com/list");
  await expect(row.getByRole("link", { name: /saffron/ })).toHaveAttribute("href", "https://www.saffron.az/");
  await expect(row.locator('a[href^="tel:"]')).toHaveCount(2);
  await expect(row.getByRole("link", { name: /Yol göstər/ })).toHaveAttribute(
    "href",
    "https://www.google.com/maps/dir/?api=1&destination=40.372%2C49.837",
  );
  await expect(app.row("Pis Link").getByRole("link")).toHaveCount(1); // directions only
  for (const link of await page.locator('a[target="_blank"]').all()) {
    await expect(link).toHaveAttribute("rel", "noopener noreferrer");
  }
});

test("a marker highlights its row, and a row its marker", async ({ page, app }) => {
  await page.goto("/?q=x");
  await expect(app.map.locator("button[aria-pressed]")).toHaveCount(3);

  await app.marker("Buta").click();
  await expect(app.title("Buta")).toHaveAttribute("aria-pressed", "true");
  await expect(app.row("Buta")).toBeInViewport();

  await app.title("Köhnə Şəhər").click();
  await expect(app.marker("Köhnə Şəhər")).toHaveAttribute("aria-pressed", "true");
  await expect(app.marker("Buta")).toHaveAttribute("aria-pressed", "false");
  await expect(app.marker("Köhnə Şəhər")).toBeInViewport();
});

test("on a phone the map stays in view while the list scrolls", async ({ page, app, api }) => {
  const results = Array.from({ length: 20 }, (_, id) => 
    place({ id, name: `Yer ${id}`, lat: 40.372 - id * 0.0005 }),
  );
  api.answer = response({ results });
  await page.goto("/?q=x");
  await app.title("Yer 19").click();
  await expect(app.title("Yer 19")).toBeInViewport();
  await expect(app.marker("Yer 19")).toBeInViewport();
  await expect(app.map).toBeInViewport({ ratio: 0.99 });

  // Going back up, the row stops below the map and not behind it.
  await app.marker("Yer 3").press("Enter");
  await expect(app.title("Yer 3")).toBeInViewport();
  if (page.viewportSize()!.width < 600) {
    const map = (await app.map.boundingBox())!;
    await expect
      .poll(async () => (await app.title("Yer 3").boundingBox())!.y)
      .toBeGreaterThanOrEqual(map.y + map.height);
  }
});

test("no glass lies under the zoom buttons", async ({ page, app, api }) => {
  api.answer = response({ results: [place({ name: "Uzaq", lat: 40.4453, lng: 49.9425 })] });
  await page.goto("/?q=x");
  const zoom = (await app.map.getByRole("button", { name: "Yaxınlaşdır" }).boundingBox())!;
  await expect(app.marker("Uzaq")).toBeInViewport();
  await expect
    .poll(async () => {
      const glass = (await app.marker("Uzaq").boundingBox())!;
      return glass.x + glass.width;
    })
    .toBeLessThanOrEqual(zoom.x);
});

test("a glass that is dragged there goes under the zoom buttons and the credits", async ({ page, app, api }) => {
  api.answer = response({ results: [place({ name: "Tək" })] });
  await page.goto("/?q=x");
  const middle = async (locator: Locator) => {
    const { x, y, width, height } = (await locator.boundingBox())!;
    return { x: x + width / 2, y: y + height / 2 };
  };
  const targets = [
    app.map.getByRole("button", { name: "Yaxınlaşdır" }),
    app.map.getByRole("link", { name: "© OpenStreetMap contributors" }),
  ];
  for (const target of targets) {
    await expect(app.marker("Tək")).toBeInViewport();
    const [from, to, map] = [await middle(app.marker("Tək")), await middle(target), (await app.map.boundingBox())!];
    // Drags the map, not the glass, by the same distance.
    const start = to.x > from.x ? map.x + 15 : map.x + map.width - 15;
    const height = map.y + map.height * 0.55; // below the zoom buttons
    await page.mouse.move(start, height);
    await page.mouse.down();
    await page.mouse.move(start + to.x - from.x, height + to.y - from.y, { steps: 5 });
    await page.waitForTimeout(100); // a drag that ends standing still doesn't glide on
    await page.mouse.up();
    const glass = await middle(app.marker("Tək"));
    expect(Math.hypot(glass.x - to.x, glass.y - to.y)).toBeLessThan(15);
    const isOnTop = await target.evaluate(
      (element, { x, y }) => element.contains(document.elementFromPoint(x, y)),
      to,
    );
    expect(isOnTop).toBe(true);
  }
});

test.describe("glasses close together", () => {
  // The first two are at the same spot, the third is 8 m away. The last keeps the map zoomed out.
  const crowded = [
    place({ id: 1, name: "Bir", lat: 40.3722, lng: 49.8371 }),
    place({ id: 2, name: "İki", lat: 40.3722, lng: 49.8371 }),
    place({ id: 3, name: "Üç", lat: 40.37227, lng: 49.8371 }),
    place({ id: 4, name: "Uzaq", lat: 40.3622, lng: 49.8471 }),
  ];

  /** The places whose glass can be tapped in its middle. */
  const reachable = (page: Page) =>
    page.locator(".map-panel button[aria-pressed]").evaluateAll((buttons) =>
      buttons
        .filter((button) => {
          const { x, y, width, height } = button.querySelector("svg")!.getBoundingClientRect();
          return button.contains(document.elementFromPoint(x + width / 2, y + height / 2));
        })
        .map((button) => button.getAttribute("aria-label")!.split(",")[0]),
    );

  test("a tap zooms in until they are apart", async ({ page, app, api }) => {
    api.answer = response({ results: crowded });
    await page.goto("/?q=x");
    await expect(app.marker("Uzaq")).toBeInViewport();
    expect(await reachable(page)).not.toEqual(expect.arrayContaining(["Bir", "İki", "Üç"]));

    await app.marker("Bir").click();
    await expect.poll(() => reachable(page)).toEqual(expect.arrayContaining(["Bir", "İki", "Üç"]));
    for (const name of ["İki", "Üç"]) {
      await app.marker(name).click();
      await expect(app.title(name)).toHaveAttribute("aria-pressed", "true");
    }
  });

  test("the selected glass never hides another one", async ({ page, app, api }) => {
    api.answer = response({ results: crowded });
    await page.goto("/?q=x");
    await app.title("Üç").click();
    await expect.poll(() => reachable(page)).toEqual(expect.arrayContaining(["Bir", "İki", "Üç"]));

    // Also after zooming out again, when they do overlap
    for (let step = 0; step < 5; step++) {
      await app.map.getByRole("button", { name: "Uzaqlaşdır" }).click();
      const order = (name: string) =>
        app.marker(name).evaluate((button) =>
          Number(button.closest<HTMLElement>(".maplibregl-marker")!.style.zIndex),
        );
      expect(await order("Üç")).toBeLessThan(Math.min(await order("Bir"), await order("İki")));
    }
    // A tap on the selected glass separates them again.
    await app.marker("Üç").press("Enter");
    await expect.poll(() => reachable(page)).toEqual(expect.arrayContaining(["Bir", "İki", "Üç"]));
  });
});

test("a marker never moves the search point", async ({ page, app, api }) => {
  await page.goto("/?q=x");
  await app.marker("Buta").click();
  await expect(app.title("Buta")).toHaveAttribute("aria-pressed", "true");
  expect(api.requests).toHaveLength(1);
});

test("widened radius, unknown attributes and all of Baku", async ({ page, app, api }) => {
  api.answer = response({
    filters: { attributes: ["quiet"] },
    applied: { categories: ["cafe"], radius_m: 3000, radius_expanded: true },
    not_applied: [{ attribute: "quiet", reason: "no data yet" }],
    results: PLACES,
  });
  await page.goto("/?q=x");
  await expect(app.notices).toContainText("Yaxında az yer var idi, 3 km-ə qədər axtardıq");
  await expect(app.notices).toContainText("“sakit”: bu barədə hələ məlumatımız yoxdur");

  const wholeCity = { name_query: "Kendci", radius_m: null, radius_expanded: true, whole_city: true };
  api.answer = response({ applied: wholeCity, results: PLACES });
  await app.search("Kendci hardadir");
  await expect(app.notices).toContainText("Yaxında tapmadıq, bütün Bakıda axtardıq");
  await expect(page.getByRole("listitem").filter({ hasText: /^bütün Bakı$/ })).toBeVisible();
  await expect(app.notices).not.toContainText("null");

  api.answer = response({ applied: wholeCity, results: [] });
  await app.search("Kendcii hardadir");
  await expect(app.notices).toContainText("Bakıda bu adda yer tapmadıq");
  await expect(app.notices).not.toContainText("məsafə");
});

test("empty results and an unsupported query offer a way on", async ({ page, app, api }) => {
  api.answer = response({ applied: { categories: ["bar"], radius_m: 10_000 }, results: [] });
  await page.goto("/?q=x");
  await expect(app.notices).toContainText("10 km-ə qədər uyğun yer tapmadıq");
  await expect(app.notices).toContainText("Başqa sözlərlə yaz");

  api.answer = unsupported;
  await app.search("hava necədir");
  await expect(app.notices).toContainText("Biz yemək, içmək və qəlyan üçün yer tapırıq");
  await expect(app.notices).not.toContainText("never shown");
  api.answer = response({ results: PLACES });
  await page.getByRole("button", { name: "yaxında çayxana" }).click();
  await expect(app.rows).toHaveCount(3);
});

test("says so when nobody understood the query, and shows no places", async ({ page, app, api }) => {
  api.answer = notUnderstood;
  await page.goto("/?q=hava");
  for (const [language, text] of [
    ["AZ, Azərbaycanca", "Nə axtardığını başa düşmədik"],
    ["RU, Русский", "Не поняли, что ты ищешь"],
    ["EN, English", "We didn't understand what you're looking for"],
  ] as const) {
    await page.getByRole("button", { name: language }).click();
    await expect(app.notices).toContainText(text);
  }
  await expect(app.notices).not.toContainText("never shown");
  await expect(app.rows).toHaveCount(0);
  await expect(app.map.locator("button[aria-pressed]")).toHaveCount(0);
  api.answer = response({ results: PLACES });
  await page.getByRole("button", { name: "tea house nearby" }).click();
  await expect(app.rows).toHaveCount(3);
});

test("the reasons are the requested attributes only", async ({ page, app, api }) => {
  api.answer = response({
    applied: { categories: ["cafe"], attributes: ["wifi"], open_now: true },
    results: [
      place({ id: 1, name: "Var", category: "cafe", open_status: "open", attributes: { wifi: true } }),
      place({ id: 2, name: "Bilinmir", category: "cafe", open_status: "open" }),
    ],
  });
  await page.goto("/?q=x");
  await expect(app.row("Var")).toContainText("Uyğundur: Wi-Fi");
  await expect(app.row("Bilinmir")).toContainText("Kafe, açıqdır");
  await expect(app.row("Bilinmir")).not.toContainText("Uyğundur");
});

test("two places are in sight after a search", async ({ page, app, api }) => {
  const full = {
    address: "Rəzulzadə küçəsi 12",
    phone: "+994 70 351 15 50",
    website: "https://www.facebook.com/OldCity1995Clubofficial",
    attributes: { wifi: true, late_night: true },
  };
  api.answer = response({
    applied: { categories: ["bar"], attributes: ["wifi"], radius_m: 3000, radius_expanded: true },
    results: [1, 2, 3].map((id) => place({ id, name: `Bar ${id}`, open_status: "open", ...full })),
  });
  await page.goto("/");
  await app.search("wifi olan bar"); // the browser denies the location, which adds a notice
  await expect(app.rows).toHaveCount(3);
  await expect(page.getByText("Fəvvarələr meydanından axtarırıq")).toBeVisible();
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  await expect(app.title("Bar 1")).toBeInViewport({ ratio: 1 });
  await expect(app.title("Bar 2")).toBeInViewport({ ratio: 1 });
});

test("a problem has a text and a way to try again", async ({ page, app, api }) => {
  api.answer = 502;
  await page.goto("/?q=x");
  await expect(page.getByRole("alert").filter({ hasText: "Axtarış indi işləmir" })).toBeVisible();
  api.answer = 504;
  await page.getByRole("button", { name: "Yenidən yoxla" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Cavab çox gecikdi" })).toBeVisible();
  api.answer = response({ results: PLACES });
  await page.getByRole("button", { name: "Yenidən yoxla" }).click();
  await expect(app.rows).toHaveCount(3);
});

test("refuses an empty and a too long query", async ({ page, app, api }) => {
  await page.goto("/");
  await app.submit.click();
  await expect(app.box).toHaveAccessibleDescription("Əvvəlcə nə axtardığını yaz");
  await expect(app.box).toHaveAttribute("maxlength", "300");
  await page.goto(`/?q=${"a".repeat(301)}`);
  await expect(app.notices).toContainText("ən çoxu 300 simvol");
  expect(api.requests).toHaveLength(0);
});

test("says when it is slow", async ({ page, app, api }) => {
  await page.clock.install();
  api.answer = () => new Promise(() => {});
  await page.goto("/?q=x");
  await expect(app.notices).toContainText("Axtarırıq…");
  await page.clock.fastForward(4100);
  await expect(app.notices).toContainText("Həmişəkindən uzun çəkir");
});

test("a late old answer never replaces a newer one", async ({ page, app, api }) => {
  let release = () => {};
  const wait = new Promise<void>((resolve) => (release = resolve));
  api.answer = async (route, { query }) => {
    if (query === "old") await wait;
    const json = response({ results: [place({ name: query })] });
    await route.fulfill({ json }).catch(() => {}); // the browser has cancelled the old one
  };
  await page.goto("/?q=old");
  await expect.poll(() => api.requests.length).toBe(1);
  const cancelled = page.waitForEvent("requestfailed", (request) => request.url().endsWith("/api/search"));
  await app.search("new");
  await cancelled;
  await expect(app.title("new")).toBeVisible();
  release();
  await page.waitForTimeout(300);
  await expect(app.rows).toHaveCount(1);
  await expect(app.title("new")).toBeVisible();
});

test("reload and the back button work", async ({ page, app, api }) => {
  await page.goto("/");
  await app.search("bir");
  await expect(app.rows).toHaveCount(3);
  await app.search("iki");
  await expect.poll(() => api.requests.at(-1)?.query).toBe("iki");
  await page.reload();
  await expect(app.box).toHaveValue("iki");
  await expect(app.rows).toHaveCount(3);

  await page.goBack();
  await expect(app.box).toHaveValue("bir");
  await expect.poll(() => api.requests.at(-1)?.query).toBe("bir");
  await page.goBack();
  await expect(app.box).toHaveValue("");
  await expect(page.getByRole("button", { name: "indi açıq bar" })).toBeVisible();
  await page.goForward();
  await expect(app.rows).toHaveCount(3);
});

test("the language can be changed and is remembered", async ({ page, app }) => {
  await page.goto("/?q=x");
  await expect(page.locator("html")).toHaveAttribute("lang", "az");
  await expect(app.rows).toHaveCount(3);

  await page.getByRole("button", { name: "RU, Русский" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "ru");
  await expect(app.row("Buta")).toContainText("Чайхана, закрыто");
  await expect(page).toHaveTitle("Soraq: поиск мест в Баку");
  await expect(app.map.getByRole("button", { name: "Приблизить" })).toBeVisible();

  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "ru");
  await expect(app.box).toHaveAttribute("placeholder", "Что ищешь?");
  expect(await (await page.request.get("/")).text()).toContain('<html lang="ru"');
});

test("the coordinates go to our API only, and never into the URL or the storage", async ({ page, app, api, context }) => {
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation(HOME);
  const urls: string[] = [];
  page.on("request", (request) => urls.push(request.url()));
  await page.goto("/");
  await app.search("bar");
  await expect(app.rows).toHaveCount(3);
  expect(api.requests[0]).toMatchObject({ lat: HOME.latitude, lng: HOME.longitude });

  const stored = await page.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }, document.cookie]));
  for (const text of [...urls, page.url(), stored]) {
    expect(text).not.toContain("40.40");
    expect(text).not.toContain("49.86");
  }
});
