import maplibregl, { type GeoJSONSource } from "maplibre-gl";
import type { FeatureCollection, Polygon, MultiLineString } from "geojson";
import type { UrbanEvent } from "@/lib/api";

type Point = [number, number];
type Properties = { color: string };
type Metrics = { cx: number; cy: number; radius: number };
const FILL_SOURCE = "nexus-impact-fill";
const LINE_SOURCE = "nexus-impact-outline";
const FILL_LAYER = "nexus-impact-fill-layer";
const LINE_LAYER = "nexus-impact-outline-layer";
const EARTH_RADIUS = 6371008.8;
const COLORS: Record<string, string> = {
  accident: "#ef4444", flood: "#3b82f6", roadwork: "#f59e0b",
  protest: "#a855f7", fire: "#f97316", weather: "#06b6d4", other: "#64748b",
};
const EMPTY_FILL: FeatureCollection<Polygon, Properties> = { type: "FeatureCollection", features: [] };
const EMPTY_LINES: FeatureCollection<MultiLineString, Properties> = { type: "FeatureCollection", features: [] };

function circle(cx: number, cy: number, radius: number, steps = 96): Point[] {
  return Array.from({ length: steps }, (_, i) => {
    const angle = i * 2 * Math.PI / steps;
    return [cx + Math.cos(angle) * radius, cy + Math.sin(angle) * radius];
  });
}

function destination(lat: number, lng: number, meters: number, bearing: number): Point {
  const a = lat * Math.PI / 180;
  const b = lng * Math.PI / 180;
  const d = meters / EARTH_RADIUS;
  const lat2 = Math.asin(Math.sin(a) * Math.cos(d) + Math.cos(a) * Math.sin(d) * Math.cos(bearing));
  const lng2 = b + Math.atan2(Math.sin(bearing) * Math.sin(d) * Math.cos(a), Math.cos(d) - Math.sin(a) * Math.sin(lat2));
  return [lng2 * 180 / Math.PI, lat2 * 180 / Math.PI];
}

function cross(a: Point, b: Point, p: Point) {
  return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]);
}

function clip(subject: Point[], boundary: Point[]): Point[] {
  let polygon = subject;
  for (let i = 0; i < boundary.length; i++) {
    const a = boundary[i];
    const b = boundary[(i + 1) % boundary.length];
    const input = polygon;
    polygon = [];
    if (!input.length) break;
    for (let j = 0; j < input.length; j++) {
      const current = input[j];
      const previous = input[(j + input.length - 1) % input.length];
      const d1 = cross(a, b, current);
      const d0 = cross(a, b, previous);
      const inside = d1 >= -1e-7;
      if (inside !== (d0 >= -1e-7)) {
        const denominator = d0 - d1;
        if (Math.abs(denominator) > 1e-12) {
          const t = d0 / denominator;
          polygon.push([
            previous[0] + t * (current[0] - previous[0]),
            previous[1] + t * (current[1] - previous[1]),
          ]);
        }
      }
      if (inside) polygon.push(current);
    }
  }
  return polygon;
}

function clipSegment(a: Point, b: Point, cx: number, cy: number, r: number): [Point, Point] | null {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const fx = a[0] - cx;
  const fy = a[1] - cy;
  const qa = dx * dx + dy * dy;
  if (qa < 1e-12) return null;
  const qb = 2 * (fx * dx + fy * dy);
  const qc = fx * fx + fy * fy - r * r;
  const cuts = [0, 1];
  const disc = qb * qb - 4 * qa * qc;
  if (disc >= 0) {
    const root = Math.sqrt(disc);
    const u = (-qb - root) / (2 * qa);
    const v = (-qb + root) / (2 * qa);
    if (u > 0 && u < 1) cuts.push(u);
    if (v > 0 && v < 1) cuts.push(v);
  }
  cuts.sort((x, y) => x - y);
  for (let i = 0; i < cuts.length - 1; i++) {
    const t0 = cuts[i];
    const t1 = cuts[i + 1];
    const mid = (t0 + t1) / 2;
    const mx = fx + mid * dx;
    const my = fy + mid * dy;
    if (mx * mx + my * my <= r * r) {
      return [[a[0] + t0 * dx, a[1] + t0 * dy], [a[0] + t1 * dx, a[1] + t1 * dy]];
    }
  }
  return null;
}

export function createImpactRadiusOverlay(map: maplibregl.Map, getCircle: () => Metrics, beforeLayer: string) {
  let destroyed = false;
  let events: UrbanEvent[] = [];
  map.addSource(FILL_SOURCE, { type: "geojson", data: EMPTY_FILL });
  map.addSource(LINE_SOURCE, { type: "geojson", data: EMPTY_LINES });
  map.addLayer({
    id: FILL_LAYER, type: "fill", source: FILL_SOURCE,
    paint: { "fill-color": ["get", "color"], "fill-opacity": 0.14 },
  }, beforeLayer);
  map.addLayer({
    id: LINE_LAYER, type: "line", source: LINE_SOURCE,
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": ["get", "color"], "line-width": 2, "line-opacity": 0.9, "line-dasharray": [3, 3] },
  }, beforeLayer);

  function refresh() {
    if (destroyed) return;
    const { cx, cy, radius } = getCircle();
    const view = circle(cx, cy, Math.max(1, radius - 4));
    const fills: FeatureCollection<Polygon, Properties> = { type: "FeatureCollection", features: [] };
    const lines: FeatureCollection<MultiLineString, Properties> = { type: "FeatureCollection", features: [] };

    for (const event of events) {
      if (event.status !== "active" || (event.impact_radius_m ?? 0) <= 0) continue;
      const color = COLORS[event.category] ?? COLORS.other;
      const impact = Array.from({ length: 96 }, (_, i): Point => {
        const [lon, lat] = destination(
          event.location.latitude, event.location.longitude,
          event.impact_radius_m, 2 * Math.PI * i / 96,
        );
        const p = map.project([lon, lat]);
        return [p.x, p.y];
      });
      const clipped = clip(impact, view);
      if (clipped.length >= 3) {
        const ring = clipped.map(p => {
          const ll = map.unproject(p);
          return [ll.lng, ll.lat];
        });
        ring.push([...ring[0]]);
        fills.features.push({
          type: "Feature", properties: { color },
          geometry: { type: "Polygon", coordinates: [ring] },
        });
      }
      const paths: number[][][] = [];
      for (let i = 0; i < impact.length; i++) {
        const segment = clipSegment(impact[i], impact[(i + 1) % impact.length], cx, cy, Math.max(1, radius - 4));
        if (!segment) continue;
        paths.push(segment.map(p => {
          const ll = map.unproject(p);
          return [ll.lng, ll.lat];
        }));
      }
      if (paths.length) {
        lines.features.push({
          type: "Feature", properties: { color },
          geometry: { type: "MultiLineString", coordinates: paths },
        });
      }
    }
    (map.getSource(FILL_SOURCE) as GeoJSONSource | undefined)?.setData(fills);
    (map.getSource(LINE_SOURCE) as GeoJSONSource | undefined)?.setData(lines);
  }

  return {
    update(next: UrbanEvent[]) { events = next; refresh(); },
    refresh,
    destroy() {
      destroyed = true;
      if (map.getLayer(LINE_LAYER)) map.removeLayer(LINE_LAYER);
      if (map.getLayer(FILL_LAYER)) map.removeLayer(FILL_LAYER);
      if (map.getSource(LINE_SOURCE)) map.removeSource(LINE_SOURCE);
      if (map.getSource(FILL_SOURCE)) map.removeSource(FILL_SOURCE);
    },
  };
}
