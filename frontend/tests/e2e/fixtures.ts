import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page, type Route } from "@playwright/test";
import type { SearchRequest, SearchResponse } from "@/lib/api/types";
import { place, response } from "../unit/sample";

export { expect, place, response };

/** In the city, but not at Fountain Square. */
export const HOME = { latitude: 40.4093, longitude: 49.8671 };

export const PLACES = [
  place({ id: 1, name: "Çay Evi", lat: 40.3722, lng: 49.8371, open_status: "open", distance_m: 260 }),
  place({ id: 2, name: "Köhnə Şəhər", lat: 40.3702, lng: 49.8391, distance_m: 410 }),
  place({ id: 3, name: "Buta", lat: 40.3689, lng: 49.8345, open_status: "closed", distance_m: 1260 }),
];

type Answer = SearchResponse | number | ((route: Route, request: SearchRequest) => Promise<void>);

export class Api {
  readonly requests: SearchRequest[] = [];
  answer: Answer = response({ applied: { categories: ["chayxana"] }, results: PLACES });

  async handle(route: Route): Promise<void> {
    const request = route.request().postDataJSON() as SearchRequest;
    this.requests.push(request);
    const { answer } = this;
    if (typeof answer === "function") await answer(route, request);
    else if (typeof answer === "number") await route.fulfill({ status: answer, json: {} });
    else await route.fulfill({ json: answer });
  }
}

export const test = base.extend<{ api: Api; app: App }>({
  api: [
    async ({ page }, use) => {
      const api = new Api();
      await page.route("**/api/search", (route) => api.handle(route));
      // An empty map: real vector tile data, but without any tiles in it
      await page.route("https://tiles.openfreemap.org/**", (route) =>
        route.request().url().endsWith("/planet")
          ? route.fulfill({
              json: { tilejson: "3.0.0", tiles: ["https://tiles.openfreemap.org/{z}/{x}/{y}.pbf"], maxzoom: 14 },
            })
          : route.fulfill({ body: "" }),
      );
      const problems: string[] = [];
      page.on("pageerror", (error) => problems.push(error.message));
      await use(api);
      expect(problems).toEqual([]);
    },
    { auto: true },
  ],
  app: async ({ page }, provide) => provide(new App(page)),
});

/** The parts of the page, by what a person sees. */
export class App {
  constructor(readonly page: Page) {}

  readonly box = this.page.getByRole("searchbox");
  readonly submit = this.page.getByRole("button", { name: "Axtar", exact: true });
  readonly rows = this.page.locator("main ol > li");
  readonly notices = this.page.getByRole("main");
  /** About the results. The line about the search point is another status. */
  readonly status = this.page.getByRole("main").getByRole("status");
  readonly map = this.page.locator(".map-panel");

  /** Without a location question: the browser has no permission, and a denied one is quick. */
  async search(text: string): Promise<void> {
    await this.box.fill(text);
    await this.submit.click();
  }

  row(name: string) {
    return this.rows.filter({ hasText: name });
  }

  title(name: string) {
    return this.rows.getByRole("button", { name, exact: true });
  }

  marker(name: string) {
    return this.map.getByRole("button", { name: new RegExp(`^${name},`) });
  }

  /** Taps the map at a point given as a share of its width and height. */
  async tapMap(x: number, y: number): Promise<void> {
    const box = (await this.map.boundingBox())!;
    await this.page.mouse.click(box.x + box.width * x, box.y + box.height * y);
  }
}

const RULES = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/** What axe finds against WCAG 2.2 AA. */
export async function problems(page: Page): Promise<string[]> {
  const { violations } = await new AxeBuilder({ page }).withTags(RULES).analyze();
  return violations.flatMap(({ id, nodes }) => nodes.map((node) => `${id}: ${node.html}`));
}
