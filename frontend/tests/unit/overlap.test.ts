import { describe, expect, it } from "vitest";
import { GLASS, MAX_ZOOM, separatingZoom, sideBySide } from "@/lib/overlap";

const HERE = { lat: 40.3722, lng: 49.8371 };
/** Moves a point by meters. */
const at = (id: number, east = 0, north = 0) => ({
  id,
  lat: HERE.lat + north / 111_320,
  lng: HERE.lng + east / 84_800,
});

/** Do two glasses cover each other on the screen at this zoom? */
function overlap(a: ReturnType<typeof at>, b: ReturnType<typeof at>, zoom: number, offsets: ReadonlyMap<number, number>) {
  const metersPerPixel = (40_075_017 * Math.cos((HERE.lat * Math.PI) / 180)) / (512 * 2 ** zoom);
  const x = ((a.lng - b.lng) * 84_800) / metersPerPixel + (offsets.get(a.id) ?? 0) - (offsets.get(b.id) ?? 0);
  const y = ((a.lat - b.lat) * 111_320) / metersPerPixel;
  return Math.abs(x) < GLASS.width - 0.5 && Math.abs(y) < GLASS.height - 0.5;
}

describe("sideBySide", () => {
  it("moves only the places that no zoom can separate", () => {
    const offsets = sideBySide([at(1), at(2, 100), at(3)]);
    expect([...offsets]).toEqual([
      [1, -GLASS.width / 2],
      [3, GLASS.width / 2],
    ]);
  });

  it("handles three at one spot, from west to east", () => {
    const offsets = sideBySide([at(1, 1), at(2, 0), at(3, -1)]);
    expect([offsets.get(3), offsets.get(2), offsets.get(1)]).toEqual([-GLASS.width, 0, GLASS.width]);
  });
});

describe("separatingZoom", () => {
  it("doesn't zoom for a glass that stands alone", () => {
    const places = [at(1), at(2, 500)];
    expect(separatingZoom(places, sideBySide(places), 1, 15)).toBe(15);
  });

  it.each([
    [[at(1), at(2, 30), at(3, 0, 25)]],
    [[at(1), at(2, 8, 8), at(3, -5, 4), at(4, 300)]],
    [[at(1), at(2)]],
    [[at(1), at(2, 3), at(3, 60)]],
  ])("zooms in until the glasses are apart (%#)", (places) => {
    const offsets = sideBySide(places);
    const zoom = separatingZoom(places, offsets, 1, 14);
    expect(zoom).toBeLessThanOrEqual(MAX_ZOOM);
    for (const other of places.slice(1)) {
      if (overlap(places[0]!, other, 14, offsets)) {
        expect(overlap(places[0]!, other, zoom, offsets)).toBe(false);
      }
    }
  });

  it("zooms no further than needed", () => {
    const places = [at(1), at(2, 30)];
    const offsets = sideBySide(places);
    const zoom = separatingZoom(places, offsets, 1, 14);
    expect(overlap(places[0]!, places[1]!, zoom - 0.5, offsets)).toBe(true);
  });

  it("stops when the chosen glass is free, so that its neighbors stay in sight", () => {
    // The two others are much closer to each other. A tap on one of them separates those.
    const places = [at(1), at(2, 40), at(3, 44)];
    const offsets = sideBySide(places);
    const zoom = separatingZoom(places, offsets, 1, 14);
    expect(overlap(places[1]!, places[2]!, zoom, offsets)).toBe(true);
    expect(separatingZoom(places, offsets, 2, zoom)).toBeGreaterThan(zoom);
  });

  it("never zooms out", () => {
    const places = [at(1), at(2)];
    expect(separatingZoom(places, sideBySide(places), 1, 21)).toBe(21);
  });
});
