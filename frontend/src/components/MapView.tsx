import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import type { FeatureCollection } from "geojson";
import { useEffect, useMemo, useRef, useState } from "react";
import { RISK_COLORS, RISK_LABELS, formatDateTime } from "../lib";
import type { Checkpoint, PlanResponse } from "../types";

// MapLibre v6 needs the worker URL set explicitly when bundling with Vite.
maplibregl.setWorkerUrl(workerUrl);

const STYLE_URL = "https://tiles.openfreemap.org/styles/positron";
const US_CENTER: [number, number] = [-96, 38.5];

interface Props {
  plan: PlanResponse | null;
  selectedId: string | null;
  hour: number;
  onSelect: (routeId: string) => void;
}

type Fc = FeatureCollection;
const EMPTY: Fc = { type: "FeatureCollection", features: [] };

/** Heatmap weight for the risk value stored in property `r{hour}` (-1 = no data, 0 = low: nothing drawn). */
const heatWeight = (hour: number): maplibregl.ExpressionSpecification => [
  "interpolate", ["linear"], ["get", `r${hour}`],
  -1, 0, 0, 0, 1, 0.3, 2, 0.55, 3, 0.8, 4, 1,
];

const selectedCase = (id: string | null, yes: unknown, no: unknown) =>
  ["case", ["==", ["get", "routeId"], id ?? ""], yes, no] as unknown as maplibregl.ExpressionSpecification;

export function MapView({ plan, selectedId, hour, onSelect }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markers = useRef<maplibregl.Marker[]>([]);
  const popup = useRef<maplibregl.Popup | null>(null);
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;
  const [ready, setReady] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);

  // Build GeoJSON once per plan. Moving the slider only changes a paint expression, never the data.
  const data = useMemo(() => (plan ? buildData(plan) : null), [plan]);

  // Create the map once.
  useEffect(() => {
    if (!container.current) return;
    const map = new maplibregl.Map({ container: container.current, style: STYLE_URL, center: US_CENTER, zoom: 3.4, attributionControl: { compact: true } });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.on("error", (e) => {
      // Single tile failures are transient; only style/worker failures are worth a banner.
      if (!(e as { sourceId?: string }).sourceId) setMapError(`The map could not be loaded: ${e.error?.message ?? "unknown error"}`);
      console.warn(e.error);
    });
    map.on("load", () => {
      map.addSource("heat", { type: "geojson", data: EMPTY });
      map.addSource("routes", { type: "geojson", data: EMPTY });
      map.addSource("checkpoints", { type: "geojson", data: EMPTY });

      map.addLayer({
        id: "heat", type: "heatmap", source: "heat",
        paint: {
          "heatmap-weight": heatWeight(0),
          "heatmap-intensity": 1,
          "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 15, 5, 30, 7, 80, 9, 200, 11, 500],
          "heatmap-opacity": 0.75,
          "heatmap-color": [
            "interpolate", ["linear"], ["heatmap-density"],
            0, "rgba(46,158,91,0)", 0.1, "rgba(46,158,91,0.55)", 0.3, "rgba(230,194,41,0.7)",
            0.5, "rgba(240,138,36,0.8)", 0.75, "rgba(215,38,61,0.9)", 1, "rgba(91,26,139,1)",
          ],
        },
      });
      map.addLayer({
        id: "routes-casing", type: "line", source: "routes",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": "#fff", "line-width": selectedCase(null, 10, 7) },
      });
      map.addLayer({
        id: "routes-line", type: "line", source: "routes",
        layout: { "line-cap": "round", "line-join": "round", "line-sort-key": selectedCase(null, 1, 0) as never },
        paint: { "line-color": selectedCase(null, "#1560d4", "#7b8794"), "line-width": selectedCase(null, 6, 4) },
      });
      map.addLayer({
        id: "checkpoints", type: "circle", source: "checkpoints",
        paint: {
          "circle-color": ["get", "color"],
          "circle-radius": selectedCase(null, 7, 4.5),
          "circle-stroke-color": "#fff",
          "circle-stroke-width": 2,
          "circle-opacity": selectedCase(null, 1, 0.75),
        },
      });

      const pointer = () => (map.getCanvas().style.cursor = "pointer");
      const reset = () => (map.getCanvas().style.cursor = "");
      for (const layer of ["routes-line", "checkpoints"]) {
        map.on("mouseenter", layer, pointer);
        map.on("mouseleave", layer, reset);
      }
      map.on("click", "routes-line", (e) => {
        const id = e.features?.[0]?.properties?.routeId;
        if (id) onSelectRef.current(id);
      });
      map.on("click", "checkpoints", (e) => {
        const f = e.features?.[0];
        if (!f) return;
        const cp = JSON.parse(f.properties.cp) as Checkpoint;
        onSelectRef.current(f.properties.routeId);
        popup.current?.remove();
        popup.current = new maplibregl.Popup({ maxWidth: "280px" })
          .setLngLat([cp.lon, cp.lat])
          .setDOMContent(popupContent(cp))
          .addTo(map);
      });
      setReady(true);
    });

    return () => {
      popup.current?.remove();
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // New plan: load data, place A/B markers, fit view.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    popup.current?.remove();
    markers.current.forEach((m) => m.remove());
    markers.current = [];
    (map.getSource("heat") as maplibregl.GeoJSONSource).setData(data?.heat ?? EMPTY);
    (map.getSource("routes") as maplibregl.GeoJSONSource).setData(data?.routes ?? EMPTY);
    (map.getSource("checkpoints") as maplibregl.GeoJSONSource).setData(data?.checkpoints ?? EMPTY);
    if (!plan || !data) return;

    const first = plan.routes[0].geometry;
    markers.current = [
      new maplibregl.Marker({ element: pin("A", "#1f2933") }).setLngLat(first[0] as [number, number]).addTo(map),
      new maplibregl.Marker({ element: pin("B", "#1f2933") }).setLngLat(first[first.length - 1] as [number, number]).addTo(map),
    ];
    const bounds = new maplibregl.LngLatBounds();
    plan.routes.forEach((r) => r.geometry.forEach((p) => bounds.extend(p as [number, number])));
    map.fitBounds(bounds, { padding: { top: 60, bottom: 150, left: 60, right: 60 }, duration: 800 });
  }, [plan, data, ready]);

  // Selected route changes styling only.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    map.setPaintProperty("routes-casing", "line-width", selectedCase(selectedId, 10, 7));
    map.setPaintProperty("routes-line", "line-color", selectedCase(selectedId, "#1560d4", "#7b8794"));
    map.setPaintProperty("routes-line", "line-width", selectedCase(selectedId, 6, 4));
    map.setLayoutProperty("routes-line", "line-sort-key", selectedCase(selectedId, 1, 0));
    map.setPaintProperty("checkpoints", "circle-radius", selectedCase(selectedId, 7, 4.5));
    map.setPaintProperty("checkpoints", "circle-opacity", selectedCase(selectedId, 1, 0.75));
  }, [selectedId, ready]);

  // Slider: swap which hour's value drives the heatmap. At most one update per animation frame.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const frame = requestAnimationFrame(() => map.setPaintProperty("heat", "heatmap-weight", heatWeight(hour)));
    return () => cancelAnimationFrame(frame);
  }, [hour, ready]);

  return (
    <div className="map-wrap">
      <div ref={container} className="map" />
      {mapError && <div className="map-error" role="alert">{mapError}</div>}
    </div>
  );
}

function buildData(plan: PlanResponse) {
  const heat: Fc = {
    type: "FeatureCollection",
    features: plan.heatmap.points.map((p) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [p.lon, p.lat] },
      properties: Object.fromEntries(p.r.map((v, h) => [`r${h}`, v])),
    })),
  };
  const routes: Fc = {
    type: "FeatureCollection",
    features: plan.routes.map((r) => ({
      type: "Feature",
      geometry: { type: "LineString", coordinates: r.geometry },
      properties: { routeId: r.id },
    })),
  };
  const checkpoints: Fc = {
    type: "FeatureCollection",
    features: plan.routes.flatMap((r) =>
      r.checkpoints.map((c) => ({
        type: "Feature" as const,
        geometry: { type: "Point" as const, coordinates: [c.lon, c.lat] },
        properties: { routeId: r.id, color: RISK_COLORS[c.risk], cp: JSON.stringify(c) },
      })),
    ),
  };
  return { heat, routes, checkpoints };
}

function pin(letter: string, color: string): HTMLElement {
  const el = document.createElement("div");
  el.className = "pin";
  el.style.background = color;
  el.textContent = letter;
  return el;
}

function popupContent(cp: Checkpoint): HTMLElement {
  const root = document.createElement("div");
  root.className = "popup";
  const add = (tag: string, text: string, cls?: string) => {
    const el = document.createElement(tag);
    el.textContent = text;
    if (cls) el.className = cls;
    root.appendChild(el);
    return el;
  };
  const title = add("strong", cp.is_destination ? "Destination" : cp.mile === 0 ? "Start" : `Mile ${cp.mile}`);
  const chip = document.createElement("span");
  chip.className = "chip";
  chip.style.background = RISK_COLORS[cp.risk];
  chip.textContent = RISK_LABELS[cp.risk];
  title.appendChild(chip);
  add("div", `ETA ${formatDateTime(cp.eta)}`);
  if (cp.weather && cp.levels) {
    add("div", `Wind ${cp.weather.wind_mph} mph · ${RISK_LABELS[cp.levels.wind_after_load_rules]}`);
    add("div", `Rain ${cp.weather.rain_in_hr} in/hr · ${RISK_LABELS[cp.levels.rain]}`);
    add("div", `Snow ${cp.weather.snow_in_hr} in/hr · ${RISK_LABELS[cp.levels.snow]}`);
  }
  add("div", cp.reason, "muted");
  if (!cp.is_destination) add("div", `Covers next ${cp.segment_miles.toFixed(0)} mi`, "muted");
  return root;
}
