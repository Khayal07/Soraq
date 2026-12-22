import type { LayerSpecification, StyleSpecification } from "maplibre-gl";
import type { Language } from "./i18n";

/** A quiet map in the colors of the app, on OpenFreeMap's vector tiles (OpenMapTiles schema). */

export type Theme = "light" | "dark";

const PALETTES = {
  light: {
    land: "#edf1ee",
    green: "#d7e5da",
    water: "#b3d1d8",
    building: "#dfe6e4",
    road: "#ffffff",
    roadEdge: "#c3d0d0",
    rail: "#a9bbbd",
    label: "#3d5a64",
    waterLabel: "#35626f",
    halo: "#edf1ee",
  },
  dark: {
    land: "#10323e",
    green: "#143d42",
    water: "#071f28",
    building: "#163c49",
    road: "#24505e",
    roadEdge: "#0c2933",
    rail: "#2f5c69",
    label: "#b4cace",
    waterLabel: "#7fa3ad",
    halo: "#0f2e39",
  },
} as const;

const FONT = ["Noto Sans Regular"];
const MAJOR = ["motorway", "trunk", "primary", "secondary"];

/** Road width in pixels by zoom level, growing with the map. */
const width = (at10: number, at14: number, at18: number) =>
  ["interpolate", ["exponential", 1.5], ["zoom"], 10, at10, 14, at14, 18, at18] as never;

export function mapStyle(theme: Theme, language: Language): StyleSpecification {
  const color = PALETTES[theme];
  const name = ["coalesce", ["get", `name:${language}`], ["get", "name:latin"], ["get", "name"]];
  const text = (size: number) => ({
    "text-field": name as never,
    "text-font": FONT,
    "text-size": size,
  });
  const label = {
    "text-color": color.label,
    "text-halo-color": color.halo,
    "text-halo-width": 1.5,
  };
  const layer = (sourceLayer: string) => ({ source: "tiles", "source-layer": sourceLayer });
  const classIn = (classes: string[]) => ["in", ["get", "class"], ["literal", classes]] as never;
  const round = { "line-cap": "round", "line-join": "round" } as const;

  const layers: LayerSpecification[] = [
    { id: "land", type: "background", paint: { "background-color": color.land } },
    {
      id: "green",
      type: "fill",
      ...layer("landcover"),
      filter: classIn(["grass", "wood"]),
      paint: { "fill-color": color.green },
    },
    { id: "park", type: "fill", ...layer("park"), paint: { "fill-color": color.green } },
    { id: "water", type: "fill", ...layer("water"), paint: { "fill-color": color.water } },
    {
      id: "building",
      type: "fill",
      ...layer("building"),
      minzoom: 14,
      paint: { "fill-color": color.building },
    },
    {
      id: "rail",
      type: "line",
      ...layer("transportation"),
      filter: ["all", ["==", ["get", "class"], "rail"], ["!=", ["get", "brunnel"], "tunnel"]],
      paint: { "line-color": color.rail, "line-width": 1 },
    },
    {
      id: "path",
      type: "line",
      ...layer("transportation"),
      minzoom: 15,
      filter: classIn(["path", "track"]),
      layout: round,
      paint: { "line-color": color.road, "line-width": 1.5 },
    },
    {
      id: "road-edge",
      type: "line",
      ...layer("transportation"),
      minzoom: 12,
      filter: classIn(["tertiary", "minor", "service", ...MAJOR]),
      layout: round,
      paint: { "line-color": color.roadEdge, "line-width": width(0, 3.2, 20) },
    },
    {
      id: "road-minor",
      type: "line",
      ...layer("transportation"),
      minzoom: 12,
      filter: classIn(["tertiary", "minor", "service"]),
      layout: round,
      paint: { "line-color": color.road, "line-width": width(0, 2, 17) },
    },
    {
      id: "road-major",
      type: "line",
      ...layer("transportation"),
      filter: classIn(MAJOR),
      layout: round,
      paint: { "line-color": color.road, "line-width": width(1.2, 4.5, 24) },
    },
    {
      id: "water-name",
      type: "symbol",
      ...layer("water_name"),
      layout: text(13),
      paint: { ...label, "text-color": color.waterLabel, "text-halo-color": color.water },
    },
    {
      id: "road-name",
      type: "symbol",
      ...layer("transportation_name"),
      minzoom: 14,
      layout: { ...text(11.5), "symbol-placement": "line" },
      paint: label,
    },
    {
      id: "station",
      type: "symbol",
      ...layer("poi"),
      minzoom: 12,
      filter: ["==", ["get", "subclass"], "subway"],
      layout: text(12),
      paint: label,
    },
    {
      id: "district",
      type: "symbol",
      ...layer("place"),
      minzoom: 10,
      maxzoom: 15,
      filter: classIn(["suburb", "quarter", "neighbourhood", "village"]),
      layout: text(12.5),
      paint: label,
    },
    {
      id: "city",
      type: "symbol",
      ...layer("place"),
      maxzoom: 13,
      filter: classIn(["city", "town"]),
      layout: text(15),
      paint: label,
    },
  ];

  return {
    version: 8,
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    // The credit is part of the page, so that it stays visible even if the map fails.
    sources: { tiles: { type: "vector", url: "https://tiles.openfreemap.org/planet", attribution: "" } },
    layers,
  };
}
