"use client";

import { Map as MapLibreMap, Marker, setWorkerUrl } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import type { SearchResult } from "@/lib/api/types";
import type { Coordinates } from "@/lib/baku";
import { placeTitle } from "@/lib/format";
import { mapStyle, type Theme } from "@/lib/map-style";
import { MAX_ZOOM, separatingZoom, sideBySide } from "@/lib/overlap";
import type { SearchPoint } from "@/lib/search-controller";
import { Glass, PointMark } from "./glass";
import { useLanguage } from "./language";

setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).href);

const START_ZOOM = 14;
const MAX_FIT_ZOOM = 16.5;
/** Baku and a good part of the peninsula around it, west-south to east-north. */
const LIMITS: [[number, number], [number, number]] = [
  [48.7, 39.6],
  [51.1, 41],
];
/** Room for the glasses, which stand on top of their points, and for the zoom buttons. */
const PADDING = { top: 60, right: 84, bottom: 40, left: 36 };
/** A selected place closer to the edge than this is moved to the center. */
const EDGE = 20;
const GLASS_HEIGHT = 40;

type Props = {
  places: SearchResult[];
  point: SearchPoint;
  selectedId: number | null;
  onSelect: (id: number) => void;
  onPick: (point: Coordinates) => void;
};

export default function ResultsMap({ places, point, selectedId, onSelect, onPick }: Props) {
  const { language, t } = useLanguage();
  const theme = useTheme();
  const container = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const [hasFailed, setHasFailed] = useState(false);
  const pick = useRef(onPick);
  const style = useMemo(() => mapStyle(theme, language), [theme, language]);
  const start = useRef({ point, style });
  const offsets = useMemo(() => sideBySide(places), [places]);

  useEffect(() => {
    pick.current = onPick;
  }, [onPick]);

  useEffect(() => {
    let created: MapLibreMap;
    try {
      created = new MapLibreMap({
        container: container.current!,
        style: start.current.style,
        center: start.current.point,
        zoom: START_ZOOM,
        minZoom: 8,
        maxZoom: MAX_ZOOM,
        maxBounds: LIMITS,
        attributionControl: false,
        dragRotate: false,
        pitchWithRotate: false,
        touchPitch: false,
      });
    } catch {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- no WebGL, happens once
      setHasFailed(true);
      return;
    }
    created.touchZoomRotate.disableRotation();
    created.keyboard.disableRotation();
    created.on("click", ({ originalEvent, lngLat }) => {
      // A tap on a glass selects the place and doesn't move the point.
      if (originalEvent.target === created.getCanvas()) pick.current({ lat: lngLat.lat, lng: lngLat.lng });
    });
    // One missing tile is no problem, but without any tile there is nothing to see.
    let hasTiles = false;
    created.on("sourcedata", ({ tile }) => {
      if (!tile || hasTiles) return;
      hasTiles = true;
      setHasFailed(false);
    });
    created.on("error", () => {
      if (!hasTiles) setHasFailed(true);
    });
    setMap(created);
    return () => {
      setMap(null);
      created.remove();
    };
  }, []);

  useEffect(() => {
    if (style !== start.current.style) map?.setStyle(style);
  }, [map, style]);

  useEffect(() => {
    map?.getCanvas().setAttribute("aria-label", t.map.label);
  }, [map, t]);

  // Show the point and everything that was found.
  const { lat, lng } = point;
  useEffect(() => {
    if (!map) return;
    if (places.length === 0) {
      map.easeTo({ center: [lng, lat] });
      return;
    }
    const lngs = [lng, ...places.map((place) => place.lng)];
    const lats = [lat, ...places.map((place) => place.lat)];
    map.fitBounds(
      [Math.min(...lngs), Math.min(...lats), Math.max(...lngs), Math.max(...lats)],
      { padding: PADDING, maxZoom: MAX_FIT_ZOOM },
    );
  }, [map, places, lat, lng]);

  /** Brings a place into view, and closer until no other glass overlaps it. */
  const reveal = useCallback((id: number) => {
    const place = places.find((item) => item.id === id);
    if (!map || !place) return;
    const zoom = separatingZoom(places, offsets, id, map.getZoom());
    if (zoom > map.getZoom()) {
      map.easeTo({ center: place, zoom });
      return;
    }
    const { x, y } = map.project(place);
    const { clientWidth, clientHeight } = map.getContainer();
    const isVisible =
      x > EDGE && x < clientWidth - EDGE && y > EDGE + GLASS_HEIGHT && y < clientHeight - EDGE;
    if (!isVisible) map.easeTo({ center: place });
  }, [map, places, offsets]);

  useEffect(() => {
    if (selectedId !== null) reveal(selectedId);
  }, [reveal, selectedId]);

  return (
    <>
      {/* A layer of its own, so that no glass covers the buttons and the credits. */}
      <div ref={container} className="isolate size-full" />
      {hasFailed && (
        <p role="status" className="absolute inset-x-0 top-0 bg-surface px-4 py-3">
          {t.map.failed}
        </p>
      )}
      {map && (
        <>
          <div className="absolute top-3 right-3 z-10 flex flex-col divide-y divide-rule rounded-lg border border-control bg-surface">
            <ZoomButton label={t.map.zoomIn} sign="M12 5V19M5 12H19" onClick={() => map.zoomIn()} />
            <ZoomButton label={t.map.zoomOut} sign="M5 12H19" onClick={() => map.zoomOut()} />
          </div>
          {/* On top of everything, but a tap goes through to the glass below. */}
          <OnMap map={map} at={point} anchor="center" order={200}>
            <PointMark />
          </OnMap>
          {places.map((place, index) => {
            const isSelected = place.id === selectedId;
            return (
              <OnMap
                key={place.id}
                map={map}
                at={place}
                anchor="bottom"
                offset={offsets.get(place.id)}
                // The best places lie on top. The selected glass is larger, so it would hide
                // others completely: it lies below them and still sticks out.
                order={isSelected ? 1 : 100 - index}
              >
                <button
                  type="button"
                  aria-label={`${placeTitle(place, language)}, ${t.status[place.open_status]}`}
                  aria-pressed={isSelected}
                  onClick={() => (isSelected ? reveal(place.id) : onSelect(place.id))}
                  className="pointer-events-auto flex min-h-11 min-w-11 items-end justify-center"
                >
                  <Glass
                    status={place.open_status}
                    isSelected={isSelected}
                    className={isSelected ? "h-15" : "h-10"}
                  />
                </button>
              </OnMap>
            );
          })}
        </>
      )}
    </>
  );
}

function ZoomButton({ label, sign, onClick }: { label: string; sign: string; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className="flex size-11 items-center justify-center"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true" className="size-5">
        <path d={sign} stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      </svg>
    </button>
  );
}

/** Keeps its children at a position on the map. */
function OnMap({
  map,
  at,
  anchor,
  offset = 0,
  order,
  children,
}: {
  map: MapLibreMap;
  at: Coordinates;
  anchor: "center" | "bottom";
  /** Pixels to the right of the position */
  offset?: number;
  order: number;
  children: ReactNode;
}) {
  const [element] = useState(() => {
    const wrapper = document.createElement("div");
    wrapper.className = "pointer-events-none"; // only the buttons inside can be tapped
    return wrapper;
  });
  const { lat, lng } = at;

  const marker = useRef<Marker | null>(null);

  useEffect(() => {
    const created = new Marker({ element, anchor, offset: [offset, 0] }).setLngLat([lng, lat]).addTo(map);
    marker.current = created;
    return () => void created.remove();
  }, [map, element, anchor, offset, lat, lng]);

  useEffect(() => {
    marker.current?.getElement().style.setProperty("z-index", String(order));
  }, [order]);

  return createPortal(children, element);
}

function useTheme(): Theme {
  const [isDark, setIsDark] = useState(() => matchMedia("(prefers-color-scheme: dark)").matches);
  useEffect(() => {
    const query = matchMedia("(prefers-color-scheme: dark)");
    const update = () => setIsDark(query.matches);
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return isDark ? "dark" : "light";
}
