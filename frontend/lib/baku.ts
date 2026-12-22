export type Coordinates = { lat: number; lng: number };

export const FOUNTAIN_SQUARE: Coordinates = { lat: 40.371, lng: 49.8366 };

/**
 * The area we have places for, plus 2 km. Longitude and latitude. Made from the database with:
 *
 *   SELECT ST_AsText(ST_Transform(ST_SimplifyPreserveTopology(ST_Buffer(ST_ConcaveHull(
 *     ST_Collect(ST_Transform(geom::geometry, 32639)), 0.5), 2000), 1000), 4326), 3) FROM places;
 */
const OUTLINE: readonly (readonly [number, number])[] = [
  [49.355, 40.109], [49.369, 40.137], [49.476, 40.224], [49.555, 40.257], [49.581, 40.322],
  [49.647, 40.337], [49.742, 40.39], [49.591, 40.451], [49.57, 40.474], [49.6, 40.499],
  [49.748, 40.473], [49.746, 40.577], [49.763, 40.592], [49.83, 40.577], [49.959, 40.608],
  [50.063, 40.606], [50.091, 40.592], [50.09, 40.555], [50.241, 40.518], [50.255, 40.486],
  [50.327, 40.489], [50.36, 40.462], [50.381, 40.418], [50.362, 40.38], [50.303, 40.351],
  [50.338, 40.329], [50.314, 40.301], [50.078, 40.326], [49.972, 40.321], [49.901, 40.35],
  [49.867, 40.326], [49.851, 40.288], [49.797, 40.27], [49.49, 39.986], [49.411, 39.93],
  [49.381, 39.94], [49.378, 39.979], [49.428, 40.034], [49.393, 40.04],
];

/** Counts how often a line going east from the point crosses the outline. */
export function isInBaku({ lat, lng }: Coordinates): boolean {
  let inside = false;
  let [previousLng, previousLat] = OUTLINE[OUTLINE.length - 1]!;
  for (const [nextLng, nextLat] of OUTLINE) {
    const crosses = nextLat > lat !== previousLat > lat;
    if (
      crosses &&
      lng < ((previousLng - nextLng) * (lat - nextLat)) / (previousLat - nextLat) + nextLng
    ) {
      inside = !inside;
    }
    [previousLng, previousLat] = [nextLng, nextLat];
  }
  return inside;
}
