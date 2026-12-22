import { expect, test, type Page } from "@playwright/test";
import type { SearchResponse } from "@/lib/api/types";

/** Searches through the page and returns what the real API answered. */
async function search(page: Page, query: string): Promise<SearchResponse> {
  const answer = page.waitForResponse("**/api/search");
  await page.goto(`/?${new URLSearchParams({ q: query })}`);
  return (await (await answer).json()) as SearchResponse;
}

for (const [query, chip] of [
  ["yaxında çayxana", "çayxana"],
  ["indi açıq bar", "indi açıq"],
  ["qəlyan çəkmək istəyirəm", "qəlyanxana"],
  ["Malacannes hardadır", "“Malacannes”"], // the rules find no names, the database does
] as const) {
  test(query, async ({ page }) => {
    const { parser, results } = await search(page, query);
    expect(parser).toBe("fallback"); // the LLM wasn't asked, so this was free
    expect(results.length).toBeGreaterThan(0);
    await expect(page.locator("main ol > li")).toHaveCount(results.length);
    await expect(page.getByRole("listitem").filter({ hasText: new RegExp(`^${chip}$`) })).toBeVisible();
  });
}

test("every place nobody checked is marked, on its card or once for the whole list", async ({ page }) => {
  for (const query of ["yaxında çayxana", "indi açıq bar"]) {
    const { results } = await search(page, query);
    const unconfirmed = results.filter(({ confirmed }) => !confirmed).length;
    expect(results.length).toBeGreaterThanOrEqual(5);
    await expect(page.locator("main ol > li")).toHaveCount(results.length);
    const isWholeList = unconfirmed === results.length;
    await expect(page.getByText("Bu yerlər son vaxtlar yoxlanmayıb")).toHaveCount(isWholeList ? 1 : 0);
    await expect(page.getByText("Son vaxtlar yoxlanmayıb", { exact: true })).toHaveCount(
      isWholeList ? 0 : unconfirmed,
    );
  }
});

test("a query without anything to search for shows no places", async ({ page }) => {
  const { not_searched } = await search(page, "hava necədir");
  expect(not_searched).toBe("not_understood");
  await expect(page.getByText("Nə axtardığını başa düşmədik")).toBeVisible();
  await expect(page.locator("main ol > li")).toHaveCount(0);
});

test("the longest query that the API accepts passes, in any alphabet", async ({ page }) => {
  const { filters } = await search(page, "ə".repeat(300));
  expect(filters).toBeTruthy();
});

test("the API's own refusal has a text", async ({ page }) => {
  await page.goto("/");
  const answer = await page.request.post("/api/search", { data: { query: "x", lat: 999, lng: 0 } });
  expect(answer.status()).toBe(422);
  expect(await answer.json()).toEqual({ error: "invalid" });
});
