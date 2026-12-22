import { expect, test } from "@playwright/test";

/** Real places and a real map: "npm run screenshots" writes them to docs/screenshots/. */
const SHOTS = [
  { name: "tea-house", query: "yaxında çayxana", isSelected: false },
  { name: "open-bar", query: "indi açıq bar", isSelected: true },
];

for (const { name, query, isSelected } of SHOTS) {
  for (const colorScheme of ["light", "dark"] as const) {
    for (const [device, viewport, deviceScaleFactor] of [
      ["phone", { width: 375, height: 812 }, 2],
      ["desktop", { width: 1280, height: 800 }, 1],
    ] as const) {
      test.describe(() => {
        test.use({ colorScheme, viewport, deviceScaleFactor });
        test(`${name} ${device} ${colorScheme}`, async ({ page }) => {
          const tiles: Promise<unknown>[] = [];
          page.on("request", (request) => {
            if (request.url().endsWith(".pbf")) tiles.push(request.response());
          });
          await page.goto(`/?${new URLSearchParams({ q: query })}`);
          const rows = page.locator("main ol > li");
          await rows.nth(1).waitFor();
          if (isSelected) await rows.nth(1).getByRole("button").first().click();
          await page.evaluate(() => window.scrollTo(0, 0));
          await expect.poll(() => tiles.length).toBeGreaterThan(3); // a phone needs only four
          await page.waitForLoadState("networkidle");
          await page.waitForTimeout(1500); // names on the map fade in
          await page.screenshot({ path: `../docs/screenshots/${name}-${device}-${colorScheme}.png` });
        });
      });
    }
  }
}
