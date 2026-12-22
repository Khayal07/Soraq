import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, place, PLACES, response, test } from "./fixtures";
import { unsupported } from "../unit/sample";

const RULES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function problems(page: Page): Promise<string[]> {
  const { violations } = await new AxeBuilder({ page }).withTags(RULES).analyze();
  return violations.flatMap(({ id, nodes }) => nodes.map((node) => `${id}: ${node.html}`));
}

for (const colorScheme of ["light", "dark"] as const) {
  test(`accessible in the ${colorScheme} theme`, async ({ page, app, api }) => {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    await page.goto("/");
    await app.submit.click();
    await expect(app.map.locator("canvas")).toBeVisible();
    expect(await problems(page)).toEqual([]);

    await page.goto("/?q=x");
    await app.title("Buta").click();
    await expect(app.marker("Buta")).toHaveAttribute("aria-pressed", "true");
    expect(await problems(page)).toEqual([]);

    api.answer = unsupported;
    await page.goto("/?q=y");
    await expect(app.notices).toContainText("Bunu tapa bilmirik");
    expect(await problems(page)).toEqual([]);

    api.answer = 502;
    await page.goto("/?q=z");
    await expect(app.notices).toContainText("Axtarış indi işləmir");
    expect(await problems(page)).toEqual([]);
  });
}

test("works with the keyboard alone, and shows the focus", async ({ page, app }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Nəticələrə keç" })).toBeFocused();
  await app.box.focus();
  await page.keyboard.type("çayxana");
  await page.keyboard.press("Enter");
  await expect(app.rows).toHaveCount(3);
  await app.title("Çay Evi").focus();
  await page.keyboard.press("Enter");
  await expect(app.marker("Çay Evi")).toHaveAttribute("aria-pressed", "true");
  await page.keyboard.press("Tab");
  const link = app.row("Çay Evi").getByRole("link").first();
  await expect(link).toBeFocused();
  expect(await link.evaluate((element) => getComputedStyle(element).outlineStyle)).toBe("solid");
});

test("everything to tap is at least 44 px, and nothing is wider than the screen", async ({ page, app, api }) => {
  api.answer = response({ results: [...PLACES, place({ id: 9, name: "Qısa", phone: "112", website: "a.az" })] });
  await page.goto("/?q=x");
  await expect(app.map.locator("button[aria-pressed]")).toHaveCount(4);
  // The credits are links inside a sentence, and the title's button covers its whole row.
  const controls = page.locator("header button, header input, main a, .map-panel button");
  for (const control of await controls.all()) {
    const box = (await control.boundingBox())!;
    const name = await control.evaluate((element) => element.outerHTML.slice(0, 150));
    expect(box.height, name).toBeGreaterThanOrEqual(43.9);
    expect(box.width, name).toBeGreaterThanOrEqual(43.9);
  }
  const overflow = () => document.documentElement.scrollWidth - document.documentElement.clientWidth;
  expect(await page.evaluate(overflow)).toBe(0);
});

test("there is no empty gap above the map on a phone", async ({ page, app }) => {
  test.skip(page.viewportSize()!.width > 600, "the map is beside the list");
  await page.goto("/?q=x");
  const text = (await page.getByText("Haradan: Fəvvarələr meydanı").boundingBox())!;
  const map = (await app.map.boundingBox())!;
  expect(map.y - text.y - text.height).toBeLessThanOrEqual(12);
});

test("the list works without the map, and the credits stay", async ({ page, app }) => {
  await page.route("https://tiles.openfreemap.org/**", (route) => route.abort());
  await page.goto("/?q=x");
  await expect(app.map).toContainText("Xəritə açılmadı");
  await expect(app.map).toContainText("© OpenStreetMap contributors");
  await expect(app.map).toContainText("OpenFreeMap © OpenMapTiles");
  await expect(app.rows).toHaveCount(3);
});

test("the search works before the map code arrives", async ({ page, app }) => {
  await page.goto("/");
  const scripts = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLScriptElement>("script[src]")].map((script) => script.src),
  );
  await page.unrouteAll();
  await page.route("**/api/search", (route) => route.fulfill({ json: response() }));
  // Only the scripts that the page itself starts with may load.
  const html = await (await page.request.get("/")).text();
  await page.route("**/_next/static/chunks/*.js", async (route) => {
    const isInitial = html.includes(new URL(route.request().url()).pathname);
    if (isInitial) await route.continue();
  });
  expect(scripts.length).toBeGreaterThan(0);
  await page.goto("/?q=x");
  await expect(app.rows).toHaveCount(1);
  await expect(app.map).toContainText("Xəritə yüklənir…");
});
