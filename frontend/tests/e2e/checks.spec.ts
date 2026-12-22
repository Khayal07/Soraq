import { expect, place, problems, response, test } from "./fixtures";

const CARD_NOTE = "Son vaxtlar yoxlanmayıb";
const LIST_NOTE = "Bu yerlər son vaxtlar yoxlanmayıb";
const never = { confirmed: false, confirmed_at: null, confirmed_by: null } as const;

const OLD = place({ id: 1, name: "Köhnə Çay", lat: 40.3722, ...never });
const OTHER = place({ id: 2, name: "Tuqay", lat: 40.3702, ...never });
const EDITED = place({ id: 3, name: "Buta", lat: 40.3689 });
const CHECKED = place({
  id: 4,
  name: "Fincan",
  lat: 40.3735,
  confirmed_at: "2026-12-20",
  confirmed_by: "hand_check",
});

test("a mixed list has the note on the card", async ({ page, app, api }) => {
  api.answer = response({ results: [OLD, EDITED, CHECKED] });
  await page.goto("/?q=x");

  await expect(app.row("Köhnə Çay").getByText(CARD_NOTE)).toBeVisible();
  await expect(app.row("Fincan").getByText("Yoxlanılıb: dekabr 2026")).toBeVisible();
  await expect(app.row("Buta")).not.toContainText(/yoxlan/i); // an OSM edit alone says nothing
  await expect(page.getByText(LIST_NOTE)).toHaveCount(0);

  // What a screen reader gets: the note is in the item of its place, and not in the status.
  await expect(app.status).toHaveText("3 yer");
  await expect(page.getByRole("main").getByRole("list").last()).toHaveAccessibleDescription("");
  await expect(app.row("Köhnə Çay")).toMatchAriaSnapshot(`
    - listitem:
      - heading "Köhnə Çay":
        - button "Köhnə Çay"
      - paragraph: 260 m
      - paragraph: Çayxana, iş saatları bilinmir
      - paragraph: Son vaxtlar yoxlanmayıb
      - link /Yol göstər/
  `);
});

test("a list without any confirmed place has the note once, above", async ({ page, app, api }) => {
  api.answer = response({ results: [OLD, OTHER] });
  await page.goto("/?q=x");

  await expect(page.getByText(LIST_NOTE)).toHaveCount(1);
  await expect(page.getByText(LIST_NOTE)).toBeInViewport();
  await expect(app.rows).toHaveCount(2);
  for (const row of await app.rows.all()) await expect(row).not.toContainText(/yoxlan/i);
  const note = (await page.getByText(LIST_NOTE).boundingBox())!;
  const first = (await app.rows.first().boundingBox())!;
  expect(note.y + note.height).toBeLessThanOrEqual(first.y);

  // What a screen reader gets: announced with the count, and again on entering the list.
  await expect(app.status).toMatchAriaSnapshot(`
    - status:
      - paragraph: 2 yer
      - paragraph: ${LIST_NOTE}
  `);
  await expect(page.getByRole("main").getByRole("list").last()).toHaveAccessibleDescription(LIST_NOTE);
});

test("the note changes with the results and with the language", async ({ page, app, api }) => {
  api.answer = response({ results: [OLD, OTHER] });
  await page.goto("/?q=x");
  await expect(page.getByText(LIST_NOTE)).toBeVisible();
  await page.getByRole("button", { name: /Русский/ }).click();
  await expect(app.status).toContainText("Эти места давно не проверяли");
  await page.getByRole("button", { name: /Azərbaycanca/ }).click();

  api.answer = response({ results: [OLD, CHECKED] });
  await app.search("y");
  await expect(app.row("Köhnə Çay")).toContainText(CARD_NOTE);
  await expect(page.getByText(LIST_NOTE)).toHaveCount(0);

  api.answer = response({ results: [OLD] });
  await app.search("z");
  await expect(app.status).toContainText("Bu yer son vaxtlar yoxlanmayıb");
});

test("social pages are labelled, also for a screen reader", async ({ page, app, api }) => {
  api.answer = response({
    results: [
      { ...OLD, website: "https://www.facebook.com/750882911663694" },
      { ...EDITED, website: "https://www.instagram.com/buta/" },
    ],
  });
  await page.goto("/?q=x");

  const facebook = app.row("Köhnə Çay").getByRole("link", { name: "Facebook Köhnə Çay (yeni pəncərədə açılır)" });
  await expect(facebook).toHaveAttribute("href", "https://www.facebook.com/750882911663694");
  await expect(app.row("Buta").getByRole("link", { name: /^Instagram Buta/ })).toBeVisible();
});

for (const colorScheme of ["light", "dark"] as const) {
  test(`both kinds of note are accessible in the ${colorScheme} theme`, async ({ page, app, api }) => {
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    for (const results of [[OLD, EDITED, CHECKED], [OLD, OTHER]]) {
      api.answer = response({ results });
      await page.goto("/?q=x");
      await expect(app.rows).toHaveCount(results.length);
      expect(await problems(page)).toEqual([]);
    }
  });
}

test("the credits are one tap away, also while the map is in view", async ({ page, app, context }) => {
  await page.goto("/?q=x");
  await expect(app.map.getByRole("link", { name: "Məlumat mənbələri" })).toBeInViewport();
  const footer = page.getByRole("main").getByRole("link", { name: "Məlumat mənbələri" });
  const [credits] = await Promise.all([context.waitForEvent("page"), footer.click()]);

  await expect(credits.getByRole("heading", { level: 1 })).toHaveText("Məlumat mənbələri");
  await expect(credits).toHaveTitle("Soraq: Məlumat mənbələri");
  for (const line of [
    "© OpenStreetMap contributors",
    "Open Database License",
    "Data from Meta. Available under CDLA Permissive 2.0.",
    "Data from Microsoft. Available under CDLA Permissive 2.0.",
    "Data from Uberall. Available under CDLA Permissive 2.0.",
    "Data from AllThePlaces. Available under CC0 1.0.",
    "Overture Maps Foundation, overturemaps.org",
    "Qəlyan barədə məlumatın bir hissəsi veb-səhifələrdəndir",
  ]) {
    await expect(credits.getByRole("main")).toContainText(line);
  }
  expect(await problems(credits)).toEqual([]);
  const overflow = () => document.documentElement.scrollWidth - document.documentElement.clientWidth;
  expect(await credits.evaluate(overflow)).toBe(0);
});

test("the credits speak the chosen language", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /Русский/ }).click();
  await page.goto("/credits");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Источники данных");
  await page.getByRole("link", { name: "Вернуться к поиску" }).click();
  await expect(page.getByRole("searchbox")).toBeVisible();
});
