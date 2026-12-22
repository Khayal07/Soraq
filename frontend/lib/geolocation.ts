import type { Coordinates } from "./baku";

const TIMEOUT_MS = 8000; // counted from the moment the person has allowed it
const MAX_AGE_MS = 60_000;

export class LocationError extends Error {
  constructor(readonly kind: "denied" | "unavailable") {
    super(kind);
  }
}

/** Shows the browser's question if it hasn't been answered yet. Throws LocationError. */
export function locate(): Promise<Coordinates> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new LocationError("unavailable"));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ lat: coords.latitude, lng: coords.longitude }),
      (error) =>
        reject(
          new LocationError(error.code === error.PERMISSION_DENIED ? "denied" : "unavailable"),
        ),
      { timeout: TIMEOUT_MS, maximumAge: MAX_AGE_MS },
    );
  });
}

/** True if locate() would not show a question. */
export async function mayLocate(): Promise<boolean> {
  try {
    const { state } = await navigator.permissions.query({ name: "geolocation" });
    return state === "granted";
  } catch {
    return false; // an old browser: better not to ask than to surprise
  }
}
