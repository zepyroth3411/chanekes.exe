import maplibregl, { type GeoJSONSource } from "maplibre-gl";
import type { FeatureCollection, Point as GeoPoint, LineString, MultiLineString } from "geojson";

/**
 * Browser-only, synthetic car traffic over the current road viewport.
 * Directed geometry is used as exported; this is NOT a traffic model, nor
 * a shortest-path/vehicle-routing engine.
 */
type Coord = [number, number];
export interface VehicleRoad {
  properties: { segment_id: string };
  geometry: LineString | MultiLineString;
}
interface Edge {
  segmentId: string;
  coordinates: Coord[];
  lengths: number[];
  total: number;
  endKey: string;
}
interface Car {
  id: number;
  path: Edge[];
  edgeIndex: number;
  distance: number;
  position: Coord;
  heading: number;
}
export interface VehicleSettings { running: boolean; count: number; speed: number }
export interface VehicleStats { active: number; available: number }
const SOURCE = "nexus-demo-vehicles";
const LAYER = "nexus-demo-vehicle-icons";
const COLORS = ["#22d3ee", "#fb923c", "#4ade80"];
const EMPTY: FeatureCollection<GeoPoint> = { type: "FeatureCollection", features: [] };
const MAX_COUNT = 50;
const METERS_PER_SECOND = 9;
const MIN_EDGE_METERS = 2;

function key(p: Coord): string {
  return p[0].toFixed(5) + ":" + p[1].toFixed(5);
}
function distance(a: Coord, b: Coord): number {
  const rad = Math.PI / 180;
  const dLat = (b[1] - a[1]) * rad;
  const dLon = (b[0] - a[0]) * rad;
  const q = Math.sin(dLat / 2) ** 2
    + Math.cos(a[1] * rad) * Math.cos(b[1] * rad) * Math.sin(dLon / 2) ** 2;
  return 12742000 * Math.asin(Math.min(1, Math.sqrt(q)));
}
function position(edge: Edge, progress: number): { point: Coord; heading: number } {
  const d = Math.max(0, Math.min(progress, edge.total));
  let left = d;
  for (let i = 0; i < edge.lengths.length; i++) {
    const length = edge.lengths[i];
    if (left <= length || i === edge.lengths.length - 1) {
      const a = edge.coordinates[i];
      const b = edge.coordinates[i + 1];
      const t = length > 0 ? Math.max(0, Math.min(1, left / length)) : 0;
      const point: Coord = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
      const dx = (b[0] - a[0]) * Math.cos(point[1] * Math.PI / 180);
      const dy = b[1] - a[1];
      return { point, heading: (Math.atan2(dx, dy) * 180 / Math.PI + 360) % 360 };
    }
    left -= length;
  }
  return { point: edge.coordinates[edge.coordinates.length - 1], heading: 0 };
}
function buildRoadNetwork(features: VehicleRoad[]) {
  const edges: Edge[] = [];
  const outgoing = new Map<string, Edge[]>();
  const seen = new Set<string>();
  for (const feature of features) {
    const sid = feature.properties.segment_id;
    const lines = feature.geometry.type === "LineString"
      ? [feature.geometry.coordinates] : feature.geometry.coordinates;
    for (const raw of lines) {
      const coords = raw.filter(p => Number.isFinite(p[0]) && Number.isFinite(p[1]))
        .map(p => [p[0], p[1]] as Coord);
      if (coords.length < 2) continue;
      const unique = sid + ":" + key(coords[0]) + ":" + key(coords[coords.length - 1]);
      if (seen.has(unique)) continue;
      const lengths = coords.slice(1).map((p, i) => distance(coords[i], p));
      const total = lengths.reduce((sum, len) => sum + len, 0);
      if (!Number.isFinite(total) || total < MIN_EDGE_METERS) continue;
      seen.add(unique);
      const edge: Edge = { segmentId: sid, coordinates: coords, lengths, total,
        endKey: key(coords[coords.length - 1]) };
      edges.push(edge);
      const origin = key(coords[0]);
      const group = outgoing.get(origin) ?? [];
      group.push(edge);
      outgoing.set(origin, group);
    }
  }
  return { edges, outgoing };
}
function sprite(map: maplibregl.Map, id: string, color: string) {
  if (map.hasImage(id)) return;
  const canvas = document.createElement("canvas");
  canvas.width = 28;
  canvas.height = 40;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.fillStyle = "#020617";
  ctx.fillRect(6, 3, 16, 34);
  ctx.fillStyle = color;
  ctx.fillRect(7, 4, 14, 32);
  ctx.fillStyle = "#0c2438";
  ctx.fillRect(9, 9, 10, 8);
  ctx.fillRect(9, 23, 10, 6);
  ctx.fillStyle = "#fff7ed";
  ctx.fillRect(9, 4, 3, 3);
  ctx.fillRect(16, 4, 3, 3);
  ctx.fillStyle = "#f87171";
  ctx.fillRect(9, 33, 3, 2);
  ctx.fillRect(16, 33, 3, 2);
  map.addImage(id, ctx.getImageData(0, 0, 28, 40), { pixelRatio: 2 });
}
export function createVehicleSimulation(
  map: maplibregl.Map,
  inCircle: (coord: Coord) => boolean,
  onStats: (stats: VehicleStats) => void,
) {
  map.addSource(SOURCE, { type: "geojson", data: EMPTY });
  COLORS.forEach((color, index) => sprite(map, "nexus-demo-car-" + index, color));
  map.addLayer({
    id: LAYER, type: "symbol", source: SOURCE,
    layout: {
      "icon-image": ["get", "sprite"],
      "icon-size": 1.1,
      "icon-rotate": ["get", "heading"],
      "icon-rotation-alignment": "map",
      "icon-allow-overlap": true,
      "icon-ignore-placement": true,
    },
  });
  let network = buildRoadNetwork([]);
  let cars: Car[] = [];
  let scenarioPaths: Edge[][] | null = null;
  let slowSegments = new Set<string>();
  let normalRoads: VehicleRoad[] = [];
  let settings: VehicleSettings = { running: false, count: 30, speed: 1 };
  let frame = 0;
  let last = 0;
  let renderedAt = 0;
  let seed = 34851;
  let destroyed = false;
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  function route(): Edge[] {
    if (scenarioPaths !== null) return scenarioPaths.length ? scenarioPaths[Math.floor(random()*scenarioPaths.length)] : [];
    if (!network.edges.length) return [];
    const first = network.edges[Math.floor(random() * network.edges.length)];
    const path = [first];
    const used = new Set([first.segmentId]);
    for (let i = 0; i < 5; i++) {
      const choices = (network.outgoing.get(path[path.length - 1].endKey) ?? [])
        .filter(edge => !used.has(edge.segmentId));
      if (!choices.length) break;
      const next = choices[Math.floor(random() * choices.length)];
      path.push(next);
      used.add(next.segmentId);
    }
    return path;
  }
  function spawn(id: number): Car | null {
    const path = route();
    if (!path.length) return null;
    const distanceAlong = random() * path[0].total;
    const p = position(path[0], distanceAlong);
    return { id, path, edgeIndex: 0, distance: distanceAlong, position: p.point, heading: p.heading };
  }
  function refill() {
    if (!network.edges.length) {
      cars = [];
    } else {
      cars = Array.from({ length: settings.count }, (_, index) => spawn(index))
        .filter((car): car is Car => car !== null);
    }
    onStats({ active: cars.length, available: scenarioPaths===null?network.edges.length:scenarioPaths.length });
    draw();
  }
  function draw() {
    if (destroyed || !map.getSource(SOURCE)) return;
    const collection: FeatureCollection<GeoPoint> = {
      type: "FeatureCollection",
      features: cars.filter(car => scenarioPaths !== null || inCircle(car.position)).map(car => ({
        type: "Feature",
        properties: {
          id: car.id,
          segment_id: car.path[car.edgeIndex].segmentId,
          heading: car.heading,
          sprite: "nexus-demo-car-" + (car.id % COLORS.length),
        },
        geometry: { type: "Point", coordinates: car.position },
      })),
    };
    (map.getSource(SOURCE) as GeoJSONSource).setData(collection);
  }
  function tick(now: number) {
    if (destroyed) return;
    if (settings.running && cars.length) {
      const dt = last ? Math.min(0.1, Math.max(0, (now - last) / 1000)) : 0;
      const step = dt * METERS_PER_SECOND * settings.speed;
      for (let index = 0; index < cars.length; index++) {
        let car = cars[index];
        let budget = step * (slowSegments.has(car.path[car.edgeIndex].segmentId) ? 0.4 : 1);
        while (budget > 0 && car) {
          const edge = car.path[car.edgeIndex];
          const remaining = edge.total - car.distance;
          if (budget < remaining) {
            car.distance += budget;
            budget = 0;
          } else {
            budget -= remaining;
            if (car.edgeIndex + 1 < car.path.length) {
              car.edgeIndex++;
              car.distance = 0;
            } else {
              const next = spawn(car.id);
              if (!next) break;
              cars[index] = next;
              car = next;
              budget = 0;
            }
          }
        }
        const p = position(car.path[car.edgeIndex], car.distance);
        car.position = p.point;
        car.heading = p.heading;
      }
      if (now - renderedAt >= 50) {
        renderedAt = now;
        draw();
      }
    }
    last = now;
    frame = requestAnimationFrame(tick);
  }
  frame = requestAnimationFrame(tick);
  return {
    setRoads(features: VehicleRoad[]) {
      normalRoads = features;
      if(scenarioPaths !== null) return;
      network = buildRoadNetwork(features);
      seed = 34851;
      refill();
    },
    setScenario(features: VehicleRoad[] | null, paths: string[][] | undefined, blocked: Set<string>, slowed: Set<string>) {
      slowSegments = slowed;
      if(features === null){
        scenarioPaths = null;
        network = buildRoadNetwork(normalRoads);
      } else {
        network = buildRoadNetwork(features.filter(f=>!blocked.has(f.properties.segment_id)));
        const byId = new Map<string,Edge[]>();
        for(const edge of network.edges){
          const group=byId.get(edge.segmentId)??[];
          group.push(edge);byId.set(edge.segmentId,group);
        }
        function reverse(edge:Edge):Edge{
          const coordinates=[...edge.coordinates].reverse();
          return {...edge,coordinates,lengths:[...edge.lengths].reverse(),endKey:key(coordinates[coordinates.length-1])};
        }
        function ordered(ids:string[]):Edge[] | null {
          if(!ids.length||ids.length>120)return null;
          const first=byId.get(ids[0]);
          if(first?.length!==1)return null;
          for(const start of [first[0],reverse(first[0])]){
            const result=[start];
            for(const id of ids.slice(1)){
              const options=byId.get(id);
              if(options?.length!==1)break;
              const edge=options[0],last=result[result.length-1].endKey;
              if(key(edge.coordinates[0])===last)result.push(edge);
              else if(edge.endKey===last)result.push(reverse(edge));
              else break;
            }
            if(result.length===ids.length)return result;
          }
          return null;
        }
        scenarioPaths=paths===undefined?network.edges.map(e=>[e]):paths.map(ordered).filter((x):x is Edge[]=>x!==null);
      }
      seed=34851;refill();
      return scenarioPaths?.length??0;
    },
    setSettings(next: VehicleSettings) {
      const count = Math.max(1, Math.min(MAX_COUNT, Math.round(next.count)));
      const speed = [1, 2, 5].includes(next.speed) ? next.speed : 1;
      const countChanged = count !== settings.count;
      settings = { running: next.running, count, speed };
      if (countChanged) refill();
      if (!next.running) draw();
    },
    reset() { seed = 34851; refill(); },
    refresh: draw,
    destroy() {
      destroyed = true;
      cancelAnimationFrame(frame);
      if (map.getLayer(LAYER)) map.removeLayer(LAYER);
      if (map.getSource(SOURCE)) map.removeSource(SOURCE);
      COLORS.forEach((_, i) => {
        const id = "nexus-demo-car-" + i;
        if (map.hasImage(id)) map.removeImage(id);
      });
    },
  };
}
