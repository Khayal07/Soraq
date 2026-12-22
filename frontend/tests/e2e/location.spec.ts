import { expect, HOME, place, response, test } from "./fixtures";

const FOUNTAIN_SQUARE = { lat: 40.371, lng: 49.8366 };

/** Replaces the browser's location: it can deny, fail or never answer. */
const fakeLocation = (kind: "denied" | "timeout" | "ignored") => {
  Object.assign(window, { asked: 0 });
  navigator.geolocation.getCurrentPosition = (_, onError) => {
    (window as unknown as { asked: number }).asked++;
    if (kind === "ignored") return;
    onError?.({ code: kind === "denied" ? 1 : 3, PERMISSION_DENIED: 1 } as GeolocationPositionError);
  };
};

test("is not asked for on page load, also not with a query in the link", async ({ page, app, api }) => {
  await page.addInitScript(fakeLocation, "denied" as const);
  await page.goto("/?q=bar");
  await expect(app.rows).toHaveCount(3);
  expect(await page.evaluate("asked")).toBe(0);
  expect(api.requests[0]).toMatchObject(FOUNTAIN_SQUARE);
  await expect(page.getByText("Haradan: Fəvvarələr meydanı")).toBeVisible();
});

for (const [kind, text] of [
  ["denied", "Yerini bilmirik, Fəvvarələr meydanından axtarırıq"],
  ["timeout", "Yerini təyin edə bilmədik, Fəvvarələr meydanından axtarırıq"],
] as const) {
  test(`${kind}: searches from Fountain Square and says so`, async ({ page, app, api }) => {
    await page.addInitScript(fakeLocation, kind);
    await page.goto("/");
    await app.search("bar");
    await expect(app.rows).toHaveCount(3);
    await expect(page.getByText(text)).toBeVisible();
    expect(api.requests[0]).toMatchObject(FOUNTAIN_SQUARE);
  });
}

test("nobody has to answer the browser's question", async ({ page, app, api }) => {
  await page.addInitScript(fakeLocation, "ignored" as const);
  await page.goto("/");
  await app.search("bar");
  await expect(page.getByText("Brauzer yerini soruşur…")).toBeVisible();
  expect(api.requests).toHaveLength(0);
  await page.getByRole("button", { name: "Fəvvarələr meydanından axtar" }).click();
  await expect(app.rows).toHaveCount(3);
  expect(api.requests[0]).toMatchObject(FOUNTAIN_SQUARE);
});

test("outside Baku: says so and searches from Fountain Square", async ({ page, app, api, context }) => {
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ latitude: 40.6828, longitude: 46.3606 });
  await page.goto("/");
  await app.search("bar");
  await expect(page.getByText("Hələlik yalnız Bakıda axtarırıq")).toBeVisible();
  expect(api.requests[0]).toMatchObject(FOUNTAIN_SQUARE);
});

test("the button uses the location and repeats the search", async ({ page, app, api, context }) => {
  await page.goto("/?q=bar");
  await expect(app.rows).toHaveCount(3);
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation(HOME);
  await page.getByRole("button", { name: "Yerimdən axtar" }).click();
  await expect(page.getByText("sənin yerin")).toBeVisible();
  await expect.poll(() => api.requests.at(-1)).toMatchObject({ query: "bar", lat: HOME.latitude });
});

test("the search point is never hidden, and doesn't block the glass below it", async ({ page, app, api }) => {
  // Its glass stands right on top of Fountain Square.
  api.answer = response({ results: [place({ name: "Tam burada", lat: 40.3709, lng: 49.8366 })] });
  await page.goto("/?q=x");
  await expect(app.marker("Tam burada")).toBeVisible();
  await page.waitForTimeout(700);
  const ring = (await page.getByTestId("point").boundingBox())!;
  const order = (selector: string) =>
    page.locator(selector).evaluate((element) => Number(element.closest<HTMLElement>(".maplibregl-marker")!.style.zIndex));
  expect(await order("[data-testid=point]")).toBeGreaterThan(await order(".map-panel button[aria-pressed]"));
  await page.mouse.click(ring.x + ring.width / 2, ring.y + ring.height / 2);
  await expect(app.title("Tam burada")).toHaveAttribute("aria-pressed", "true");
  expect(api.requests).toHaveLength(1);
});

test("a tap on the map moves the point and repeats the search", async ({ page, app, api }) => {
  await page.goto("/?q=bar");
  await expect(app.map.locator("button[aria-pressed]")).toHaveCount(3);
  await page.waitForTimeout(700); // the map has moved to the places
  await app.tapMap(0.1, 0.3);
  await expect(page.getByText("xəritədə seçdiyin yer")).toBeVisible();
  await expect.poll(() => api.requests.length).toBe(2);
  const { lat, lng, query } = api.requests[1]!;
  expect(query).toBe("bar");
  expect(lat).toBeGreaterThan(40.3702);
  expect(lng).toBeLessThan(49.8366);
});
