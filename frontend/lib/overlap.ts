import type { Coordinates } from "./baku";

/** Keeps every glass on the map reachable, also where places stand close together. */

/** Two glasses at least this far apart, in one direction or the other, don't cover each other. */
export const GLASS = { width: 34, height: 44 };
export const MAX_ZOOM = 20;
const ZOOM_STEP = 0.25;
const TILE_SIZE = 512;

type Spot = Coordinates & { id: number };
/** Pixels to the east, by place. */
type Offsets = ReadonlyMap<number, number>;

/** Web Mercator, in pixels. */
function toPixels({ lat, lng }: Coordinates, zoom: number): { x: number; y: number } {
  const size = TILE_SIZE * 2 ** zoom;
  const sine = Math.sin((lat * Math.PI) / 180);
  return {
    x: ((lng + 180) / 360) * size,
    y: (0.5 - Math.log((1 + sine) / (1 - sine)) / (4 * Math.PI)) * size,
  };
}

function overlap(a: Spot, b: Spot, zoom: number, offsets: Offsets): boolean {
  const [from, to] = [toPixels(a, zoom), toPixels(b, zoom)];
  const x = from.x + (offsets.get(a.id) ?? 0) - to.x - (offsets.get(b.id) ?? 0);
  // Half a pixel of tolerance, so that glasses placed exactly side by side count as apart
  return Math.abs(x) < GLASS.width - 0.5 && Math.abs(from.y - to.y) < GLASS.height - 0.5;
}

/** Places at the same spot, which no zoom can separate, stand next to each other. */
export function sideBySide(places: readonly Spot[]): Offsets {
  const offsets = new Map<number, number>();
  const left = new Set(places);
  for (const first of places) {
    if (!left.delete(first)) continue;
    const group = [first];
    for (const member of group) {
      for (const other of left) {
        if (!overlap(member, other, MAX_ZOOM, new Map())) continue;
        left.delete(other);
        group.push(other);
      }
    }
    if (group.length === 1) continue;
    group.sort((a, b) => a.lng - b.lng || a.id - b.id);
    group.forEach(({ id }, index) =>
      offsets.set(id, (index - (group.length - 1) / 2) * GLASS.width),
    );
  }
  return offsets;
}

/**
 * The zoom at which a glass is free of the ones that overlap it now. Never zooms out, and no
 * further than needed, so that its neighbors stay in sight.
 */
export function separatingZoom(
  places: readonly Spot[],
  offsets: Offsets,
  id: number,
  zoom: number,
): number {
  const chosen = places.find((place) => place.id === id);
  if (!chosen) return zoom;
  const neighbors = places.filter(
    (place) => place !== chosen && overlap(chosen, place, zoom, offsets),
  );
  let level = zoom;
  while (level < MAX_ZOOM && neighbors.some((place) => overlap(chosen, place, level, offsets))) {
    level = Math.min(level + ZOOM_STEP, MAX_ZOOM);
  }
  return level;
}
