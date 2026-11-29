"use client";

import { useEffect, useRef, useState } from "react";
import maplibregl, { type GeoJSONSource } from "maplibre-gl";
import type { FeatureCollection, LineString, MultiLineString } from "geojson";
import "maplibre-gl/dist/maplibre-gl.css";
import { createEventPins, type EventSyncState } from "./EventPins";
import EventForm from "./EventForm";
import { createImpactRadiusOverlay } from "./ImpactRadiusOverlay";
import { createVehicleSimulation, type VehicleSettings, type VehicleStats } from "./VehicleSimulation";

import { getRoadsInViewport, calculateEventImpact, type RoadStatus, type UrbanEvent } from "@/lib/api";

const SOURCE_ID = "nexus-roads";
const ROADS_LAYER = "nexus-road-lines";
const CIRCLE_RADIUS_PX = 175;
const CIRCLE_MARGIN_PX = 12;
const REQUEST_DELAY_MS = 250;

interface RoadProperties {
  segment_id: string;
  name: string;
  highway: string;
  length_m: number;
  status: RoadStatus;
  [key: string]: unknown;
}

type RoadGeometry = LineString | MultiLineString;
type Scenario = {geometry:FeatureCollection<RoadGeometry,{kind:string;status:string;segment_id:string}> & {omitted:number};metrics:{evaluated_directions:number;lost_connections:number;recovered_connections:number};source:string;verified:boolean;paths?:string[][]};
type PublishedScenario = Scenario & {event_id:string;scenario_id:string;title:string;published_at:string;historical:boolean;priority:string;actions:string[]};
function validateScenario(s:Scenario):Scenario|null {
  try {
    if(s.geometry?.type!=="FeatureCollection"||!Array.isArray(s.geometry.features)||s.geometry.features.length>120||!s.metrics)return null;
    if(![s.metrics.evaluated_directions,s.metrics.lost_connections,s.metrics.recovered_connections,s.geometry.omitted].every(x=>Number.isSafeInteger(x)&&x>=0))return null;
    if(s.paths!==undefined&&(!Array.isArray(s.paths)||s.paths.length>20||s.paths.some(p=>!Array.isArray(p)||p.length>120||p.some(id=>typeof id!=="string"||id.length>256))))return null;
    for(const f of s.geometry.features){
      if(f.type!=="Feature"||!["selected","before","after"].includes(f.properties?.kind)||typeof f.properties.segment_id!=="string"||!["LineString","MultiLineString"].includes(f.geometry?.type))return null;
      const lines=f.geometry.type==="LineString"?[f.geometry.coordinates]:f.geometry.coordinates;
      if(!Array.isArray(lines)||!lines.length||lines.some(line=>!Array.isArray(line)||line.length<2||line.some(pt=>!Array.isArray(pt)||pt.length<2||!Number.isFinite(pt[0])||!Number.isFinite(pt[1])||Math.abs(pt[0])>180||Math.abs(pt[1])>90)))return null;
    }
    return s;
  }catch{return null;}
}
function readScenario(): Scenario | null {
  const fragment=window.location.hash;
  if(!fragment.startsWith("#scenario=")||fragment.length>65020)return null;
  try {
    return validateScenario(JSON.parse(decodeURIComponent(fragment.slice(10))) as Scenario);
  }catch{return null;}
}
const SCENARIO_SOURCE="nexus-scenario-preview";
type RoadCollection = FeatureCollection<RoadGeometry, RoadProperties>;
type Point = [number, number];
type Bounds = { west: number; south: number; east: number; north: number };
type FixedZone = {
  center: maplibregl.LngLat;
  eastEdge: maplibregl.LngLat;
  bounds: Bounds;
};

const EMPTY_COLLECTION: RoadCollection = {
  type: "FeatureCollection",
  features: [],
};

const EVENT_COLORS: Record<string, string> = {
  accident: "#ef4444", flood: "#3b82f6", roadwork: "#f59e0b",
  protest: "#a855f7", fire: "#f97316", weather: "#06b6d4", other: "#64748b",
};

function fusionColor(events: UrbanEvent[]): string {
  const categories = [...new Set(events.map(event => event.category))].sort();
  if (categories.length === 1) return EVENT_COLORS[categories[0]] ?? EVENT_COLORS.other;
  const blends: Record<string, string> = {
    "accident|fire": "#dc2626", "accident|flood": "#a855f7",
    "accident|roadwork": "#f97316", "fire|flood": "#8b5cf6",
    "flood|roadwork": "#06b6d4", "protest|roadwork": "#d946ef",
  };
  return blends[categories.join("|")] ?? "#d946ef";
}

// Recorta un tramo de línea contra un círculo en coordenadas de pantalla.
// Devuelve los extremos del tramo que quedan dentro, o null si no cruza.
function clipSegmentToCircle(
  a: Point,
  b: Point,
  cx: number,
  cy: number,
  radius: number,
): [Point, Point] | null {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const qa = dx * dx + dy * dy;
  if (qa < 1e-12) return null;

  const fx = a[0] - cx;
  const fy = a[1] - cy;
  const qb = 2 * (fx * dx + fy * dy);
  const qc = fx * fx + fy * fy - radius * radius;
  const discriminant = qb * qb - 4 * qa * qc;

  const cuts = [0, 1];
  if (discriminant >= 0) {
    const root = Math.sqrt(discriminant);
    const t1 = (-qb - root) / (2 * qa);
    const t2 = (-qb + root) / (2 * qa);
    if (t1 > 0 && t1 < 1) cuts.push(t1);
    if (t2 > 0 && t2 < 1) cuts.push(t2);
  }
  cuts.sort((x, y) => x - y);

  for (let i = 0; i < cuts.length - 1; i++) {
    const t0 = cuts[i];
    const t1 = cuts[i + 1];
    if (t1 - t0 < 1e-9) continue;
    const mid = (t0 + t1) / 2;
    const mx = fx + mid * dx;
    const my = fy + mid * dy;
    if (mx * mx + my * my <= radius * radius) {
      return [
        [a[0] + t0 * dx, a[1] + t0 * dy],
        [a[0] + t1 * dx, a[1] + t1 * dy],
      ];
    }
  }
  return null;
}

function clipRoadToCircleAt(
  map: maplibregl.Map,
  geometry: RoadGeometry,
  cx: number,
  cy: number,
  radius: number,
): MultiLineString | null {
  const result: number[][][] = [];
  const paths = geometry.type === "LineString"
    ? [geometry.coordinates]
    : geometry.coordinates;

  for (const path of paths) {
    let current: number[][] = [];
    for (let i = 1; i < path.length; i++) {
      const pa = map.project([path[i - 1][0], path[i - 1][1]]);
      const pb = map.project([path[i][0], path[i][1]]);
      const clipped = clipSegmentToCircle(
        [pa.x, pa.y], [pb.x, pb.y], cx, cy, radius,
      );

      if (!clipped) {
        if (current.length >= 2) result.push(current);
        current = [];
        continue;
      }

      const p0 = map.unproject(clipped[0]);
      const p1 = map.unproject(clipped[1]);
      const start: Point = [p0.lng, p0.lat];
      const end: Point = [p1.lng, p1.lat];

      if (current.length > 0) {
        const prev = current[current.length - 1];
        const continuous =
          Math.abs(prev[0] - start[0]) < 1e-8 &&
          Math.abs(prev[1] - start[1]) < 1e-8;
        if (!continuous) {
          if (current.length >= 2) result.push(current);
          current = [];
        }
      }
      if (current.length === 0) current.push(start);
      current.push(end);
    }
    if (current.length >= 2) result.push(current);
  }

  return result.length ? { type: "MultiLineString", coordinates: result } : null;
}

export default function UrbanMap({ reporterName }: { reporterName: string }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const circleRef = useRef<HTMLDivElement>(null);
  const fixedZoneRef = useRef<FixedZone | null>(null);
  const toggleZoneRef = useRef<() => void>(() => {});
  const redrawRef = useRef<() => void>(() => {});
  const mapRef = useRef<maplibregl.Map | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);
  const roadsRef = useRef<RoadCollection>(EMPTY_COLLECTION);
  const eventsRef = useRef<UrbanEvent[]>([]);
  const eventPinsRef = useRef<ReturnType<typeof createEventPins> | null>(null);
  const placingEventRef = useRef(false);
  const vehiclesRef = useRef<ReturnType<typeof createVehicleSimulation> | null>(null);
  const vehicleSettingsRef = useRef<VehicleSettings>({ running: false, count: 30, speed: 1 });

  const [scenario,setScenario]=useState<Scenario|null>(null);
  const clearScenarioRef=useRef<()=>void>(()=>{});
  const [scenarioRoutes,setScenarioRoutes]=useState(0);
  const [published,setPublished]=useState<PublishedScenario[]>([]);
  const [activePublication,setActivePublication]=useState<PublishedScenario|null>(null);
  const [publicationOffline,setPublicationOffline]=useState(false);
  const choosePublicationRef=useRef<(id:string)=>void>(()=>{});

  const [zoneFixed, setZoneFixed] = useState(false);
  const [vehiclePanelOpen, setVehiclePanelOpen] = useState(false);
  const [vehicleSettings, setVehicleSettings] = useState<VehicleSettings>({ running: false, count: 30, speed: 1 });
  const [vehicleStats, setVehicleStats] = useState<VehicleStats>({ active: 0, available: 0 });
  const [loading, setLoading] = useState(true);
  const [roadCount, setRoadCount] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [zoomMessage, setZoomMessage] = useState(false);
  const [placingEvent, setPlacingEvent] = useState(false);
  const [eventLocation, setEventLocation] = useState<{ latitude: number; longitude: number } | null>(null);
  const [eventSegmentIds, setEventSegmentIds] = useState<string[]>([]);
  const [metrics, setMetrics] = useState({ active: 0, affected: 0, fusions: 0 });
  const [syncState, setSyncState] = useState<EventSyncState>({ status: "connecting", lastSuccessAt: null });

  useEffect(() => {
    if (!containerRef.current) return;

    let disposed = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let frame: number | null = null;
    let pins: ReturnType<typeof createEventPins> | null = null;
    let overlay: ReturnType<typeof createImpactRadiusOverlay> | null = null;
    let vehicles: ReturnType<typeof createVehicleSimulation> | null = null;
    const impactCache = new Map<string, string[]>();
    const impactPending = new Set<string>();
    const impactAbort = new AbortController();

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: "https://tiles.openfreemap.org/styles/liberty",
      center: [-106.075, 28.633],
      zoom: 14.5,
      pitch: 0,
      bearing: 0,
    });
    mapRef.current = map;
    const sizeObserver = new ResizeObserver(() => { if (!disposed) map.resize(); });
    sizeObserver.observe(containerRef.current);
    map.addControl(new maplibregl.NavigationControl(), "top-right");

    function circleRadius(): number {
      const el = map.getContainer();
      return Math.max(
        1,
        Math.min(
          CIRCLE_RADIUS_PX,
          el.clientWidth / 2 - CIRCLE_MARGIN_PX,
          el.clientHeight / 2 - CIRCLE_MARGIN_PX,
        ),
      );
    }

    function circleMetrics() {
      const el = map.getContainer();
      const fixed = fixedZoneRef.current;
      if (!fixed) {
        return {
          cx: el.clientWidth / 2,
          cy: el.clientHeight / 2,
          radius: circleRadius(),
        };
      }
      const center = map.project(fixed.center);
      const edge = map.project(fixed.eastEdge);
      const radius = Math.hypot(edge.x - center.x, edge.y - center.y);
      return { cx: center.x, cy: center.y, radius };
    }

    function boundsAroundCircle(): Bounds {
      const el = map.getContainer();
      const cx = el.clientWidth / 2;
      const cy = el.clientHeight / 2;
      const radius = circleRadius();
      const corners = [
        map.unproject([cx - radius, cy - radius]),
        map.unproject([cx + radius, cy - radius]),
        map.unproject([cx + radius, cy + radius]),
        map.unproject([cx - radius, cy + radius]),
      ];
      return {
        west: Math.min(...corners.map((p) => p.lng)),
        south: Math.min(...corners.map((p) => p.lat)),
        east: Math.max(...corners.map((p) => p.lng)),
        north: Math.max(...corners.map((p) => p.lat)),
      };
    }

    function renderCircle() {
      if (disposed || !map.getSource(SOURCE_ID)) return;
      const { cx, cy, radius } = circleMetrics();

      // La referencia visual se mueve con el terreno al fijar la zona.
      if (circleRef.current) {
        const circle = circleRef.current;
        circle.style.left = `${cx}px`;
        circle.style.top = `${cy}px`;
        circle.style.width = `${radius * 2}px`;
        circle.style.height = `${radius * 2}px`;
      }

      const eventsByRoad = new Map<string, UrbanEvent[]>();
      for (const event of eventsRef.current) {
        if (event.status !== "active") continue;
        const segmentIds = impactCache.get(event.id) ?? event.location.segment_ids ?? [];
        for (const id of new Set(segmentIds)) {
          const list = eventsByRoad.get(id) ?? [];
          list.push(event);
          eventsByRoad.set(id, list);
        }
      }
      const colored = new Map([...eventsByRoad].map(([id, items]) => [id, fusionColor(items)]));

      const clipped: RoadCollection = {
        type: "FeatureCollection",
        features: roadsRef.current.features.flatMap((feature) => {
          const geometry = clipRoadToCircleAt(
            map, feature.geometry, cx, cy, Math.max(1, radius - 4),
          );
          if (!geometry) return [];
          const color = colored.get(feature.properties.segment_id);
          return [{ ...feature, geometry, properties: { ...feature.properties, ...(color ? { event_color: color } : {}) } }];
        }),
      };
      const source = map.getSource(SOURCE_ID) as GeoJSONSource;
      source.setData(clipped);
      setRoadCount(clipped.features.length);
      const visible = new Set(clipped.features.map(feature => feature.properties.segment_id));
      let affected = 0;
      let fusions = 0;
      for (const [id, items] of eventsByRoad) {
        if (!visible.has(id)) continue;
        affected++;
        if (new Set(items.map(event => event.category)).size > 1) fusions++;
      }
      const active = eventsRef.current.filter(event => {
        if (event.status !== "active") return false;
        const p = map.project([event.location.longitude, event.location.latitude]);
        return Math.hypot(p.x - cx, p.y - cy) <= Math.max(0, radius - 20);
      }).length;
      setMetrics(old => old.active === active && old.affected === affected && old.fusions === fusions ? old : { active, affected, fusions });
      pins?.refresh();
      overlay?.refresh();
      vehicles?.refresh();
    }

    function syncEventImpacts(events: UrbanEvent[]) {
      if (disposed) return;
      eventsRef.current = events;
      overlay?.update(events);
      renderCircle();
      for (const event of events) {
        if (event.status !== "active" || (event.impact_radius_m ?? 0) <= 0) continue;
        if (impactCache.has(event.id) || impactPending.has(event.id)) continue;
        impactPending.add(event.id);
        void calculateEventImpact(event.id, impactAbort.signal)
          .then(result => {
            if (disposed || impactAbort.signal.aborted) return;
            impactCache.set(event.id, result.affected_segment_ids);
            renderCircle();
          })
          .catch(error => {
            if (!impactAbort.signal.aborted) console.error("[NEXUS Spatial]", error);
          })
          .finally(() => impactPending.delete(event.id));
      }
    }

    redrawRef.current = renderCircle;

    function scheduleRender() {
      if (frame !== null) return;
      frame = requestAnimationFrame(() => {
        frame = null;
        renderCircle();
      });
    }

    async function loadCircle() {
      if (disposed || !map.isStyleLoaded()) return;

      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      const requestId = ++requestIdRef.current;

      const bounds = fixedZoneRef.current?.bounds ?? boundsAroundCircle();

      if (
        bounds.east - bounds.west > 0.25 ||
        bounds.north - bounds.south > 0.25
      ) {
        roadsRef.current = EMPTY_COLLECTION;
        vehicles?.setRoads([]);
        setZoomMessage(true);
        setLoading(false);
        renderCircle();
        return;
      }

      setZoomMessage(false);
      setLoading(true);
      setError(null);

      try {
        const response = await getRoadsInViewport(bounds, controller.signal);
        if (disposed || controller.signal.aborted || requestId !== requestIdRef.current) {
          return;
        }
        roadsRef.current = response as unknown as RoadCollection;
        vehicles?.setRoads(roadsRef.current.features);
        renderCircle();

        setLoading(false);
      } catch (cause) {
        if (disposed || controller.signal.aborted || requestId !== requestIdRef.current) {
          return;
        }
        setLoading(false);
        setError(cause instanceof Error ? cause.message : "No se pudieron cargar las calles");
      }
    }

    function scheduleLoad() {
      if (fixedZoneRef.current) return;
      if (timer) clearTimeout(timer);
      controllerRef.current?.abort();
      timer = setTimeout(() => void loadCircle(), REQUEST_DELAY_MS);
    }

    toggleZoneRef.current = () => {
      if (fixedZoneRef.current) {
        // Regresar a exploración automática.
        fixedZoneRef.current = null;
        setZoneFixed(false);
        scheduleRender();
        scheduleLoad();
        return;
      }

      // Capturar la ubicación y el tamaño geográfico de la zona actual.
      if (timer) clearTimeout(timer);
      const el = map.getContainer();
      const cx = el.clientWidth / 2;
      const cy = el.clientHeight / 2;
      const radius = circleRadius();
      fixedZoneRef.current = {
        center: map.unproject([cx, cy]),
        eastEdge: map.unproject([cx + radius, cy]),
        bounds: boundsAroundCircle(),
      };
      setZoneFixed(true);
      scheduleRender();
      void loadCircle();
    };

    let publications:PublishedScenario[]=[];
    let chosen:string|null=null;
    let hidden=false;
    let lastPreview:string|null=null;
    let publicationTimer:ReturnType<typeof setInterval>|undefined;
    let publicationPending=false;
    const publicationAbort=new AbortController();
    function applyScenario(){
      const local=readScenario();
      const shared=local||hidden?null:(publications.find(x=>x.event_id===chosen)??publications[0]??null);
      const value=local??shared;
      const identity=local?window.location.hash:shared?shared.event_id+":"+shared.published_at:null;
      const other=map.getSource("nexus-published-footprints") as GeoJSONSource|undefined;
      other?.setData({type:"FeatureCollection",features:publications.filter(x=>x.event_id!==shared?.event_id).flatMap(x=>x.geometry.features.filter(f=>f.properties.kind==="selected").map(f=>({...f,properties:{...f.properties,event_id:x.event_id}})))});
      if(identity===lastPreview)return;
      lastPreview=identity;
      setActivePublication(shared);
      setScenario(value);
      const source=map.getSource(SCENARIO_SOURCE) as GeoJSONSource|undefined;
      if(!source)return;
      source.setData(value?.geometry??{type:"FeatureCollection",features:[]});
      const selected=value?.geometry.features.filter(f=>f.properties.kind==="selected")??[];
      const blocked=new Set(selected.filter(f=>f.properties.status==="blocked").map(f=>f.properties.segment_id));
      const slowed=new Set(selected.filter(f=>f.properties.status==="congested").map(f=>f.properties.segment_id));
      const after=value?.geometry.features.filter(f=>f.properties.kind==="after")??null;
      setScenarioRoutes(vehicles?.setScenario(after,value?.paths,blocked,slowed)??0);
      if(value){
        const next={...vehicleSettingsRef.current,running:true,count:8};
        vehicleSettingsRef.current=next;setVehicleSettings(next);vehicles?.setSettings(next);
        if(map.getLayer("nexus-demo-vehicle-icons"))map.moveLayer("nexus-demo-vehicle-icons");
      }else{
        const next={...vehicleSettingsRef.current,running:false};
        vehicleSettingsRef.current=next;setVehicleSettings(next);vehicles?.setSettings(next);
      }
      if(value?.geometry.features.length){
        const bounds=new maplibregl.LngLatBounds();
        for(const f of value.geometry.features){
          const lines=f.geometry.type==="LineString"?[f.geometry.coordinates]:f.geometry.coordinates;
          for(const line of lines)for(const pt of line)bounds.extend([pt[0],pt[1]]);
        }
        if(!bounds.isEmpty())map.fitBounds(bounds,{padding:70,maxZoom:17,duration:600});
      }
    }
    async function syncPublications(){
      if(publicationPending||disposed)return;
      publicationPending=true;
      try{
        const response=await fetch("/api/published-scenarios",{cache:"no-store",signal:publicationAbort.signal});
        if(!response.ok)throw Error("Publicaciones no disponibles");
        const data:unknown=await response.json();
        if(!Array.isArray(data)||data.length>20)throw Error("Publicaciones inválidas");
        if(disposed)return;
        const next=data.filter((x):x is PublishedScenario=>!!validateScenario(x)&&typeof x.event_id==="string"&&typeof x.scenario_id==="string"&&typeof x.title==="string"&&typeof x.published_at==="string");
        if(next[0]?.published_at!==publications[0]?.published_at){hidden=false;chosen=null;}
        publications=next;
        setPublished(next);setPublicationOffline(false);applyScenario();
      }catch{if(!disposed)setPublicationOffline(true);}
      finally{publicationPending=false;}
    }
    choosePublicationRef.current=(id)=>{chosen=id;hidden=false;window.history.replaceState(null,"",window.location.pathname+window.location.search);applyScenario();};
    clearScenarioRef.current=()=>{hidden=true;window.history.replaceState(null,"",window.location.pathname+window.location.search);applyScenario();};
    window.addEventListener("hashchange",applyScenario);
    map.once("load", () => {
      if (disposed) return;
      map.addSource(SOURCE_ID, {
        type: "geojson",
        data: EMPTY_COLLECTION,
        promoteId: "segment_id",
      });
      map.addLayer({
        id: ROADS_LAYER,
        type: "line",
        source: SOURCE_ID,
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": [
            "coalesce", ["get", "event_color"],
            ["match", ["get", "status"], "blocked", "#ef4444", "congested", "#facc15", "#22c55e"],
          ],
          "line-width": ["interpolate", ["linear"], ["zoom"], 12, 2, 16, 5, 18, 7],
          "line-opacity": 0.9,
        },
      });
      overlay = createImpactRadiusOverlay(map, circleMetrics, ROADS_LAYER);
      vehicles = createVehicleSimulation(map, coord => {
        const p = map.project(coord);
        const { cx, cy, radius } = circleMetrics();
        return Math.hypot(p.x - cx, p.y - cy) <= Math.max(0, radius - 12);
      }, setVehicleStats);
      vehiclesRef.current = vehicles;
      vehicles.setSettings(vehicleSettingsRef.current);
      pins = createEventPins(map, circleMetrics, syncEventImpacts, setSyncState);
      eventPinsRef.current = pins;

      map.on("click", event => {
        if (!placingEventRef.current) return;
        const { cx, cy, radius } = circleMetrics();
        if (Math.hypot(event.point.x - cx, event.point.y - cy) > Math.max(0, radius - 8)) return;
        const hits = map.queryRenderedFeatures(event.point, { layers: [ROADS_LAYER] });
        const segmentId = String(hits[0]?.properties?.segment_id ?? "");
        if (!segmentId) {
          setError("Selecciona una calle dentro del círculo para registrar el incidente.");
          return;
        }
        placingEventRef.current = false;
        setPlacingEvent(false);
        setEventSegmentIds([segmentId]);
        setEventLocation({ latitude: event.lngLat.lat, longitude: event.lngLat.lng });
        setError(null);
      });
      map.on("mouseenter", ROADS_LAYER, () => {
        map.getCanvas().style.cursor = placingEventRef.current ? "crosshair" : "";
      });
      map.on("mouseleave", ROADS_LAYER, () => {
        map.getCanvas().style.cursor = "";
      });

      map.addSource("nexus-published-footprints",{type:"geojson",data:{type:"FeatureCollection",features:[]}});
      map.addLayer({id:"nexus-published-footprints",type:"line",source:"nexus-published-footprints",paint:{"line-color":"#a78bfa","line-width":7,"line-opacity":0.7}});
      map.on("click","nexus-published-footprints",e=>{const id=e.features?.[0]?.properties?.event_id;if(typeof id==="string")choosePublicationRef.current(id);});
      map.addSource(SCENARIO_SOURCE,{type:"geojson",data:{type:"FeatureCollection",features:[]}});
      map.addLayer({id:SCENARIO_SOURCE+"-before",type:"line",source:SCENARIO_SOURCE,filter:["==",["get","kind"],"before"],paint:{"line-color":"#22c55e","line-width":9}});
      map.addLayer({id:SCENARIO_SOURCE+"-after",type:"line",source:SCENARIO_SOURCE,filter:["==",["get","kind"],"after"],paint:{"line-color":"#f59e0b","line-width":5,"line-dasharray":[2,2]}});
      map.addLayer({id:SCENARIO_SOURCE+"-selected",type:"line",source:SCENARIO_SOURCE,filter:["==",["get","kind"],"selected"],paint:{"line-color":["match",["get","status"],"blocked","#ef4444","congested","#f97316","#38bdf8"],"line-width":7}});
      applyScenario();
      void syncPublications();
      publicationTimer=setInterval(()=>void syncPublications(),15000);
      void loadCircle();
    });

    // Mantiene el recorte circular también durante el arrastre y zoom.
    map.on("move", scheduleRender);
    map.on("moveend", scheduleLoad);
    map.on("resize", () => {
      scheduleRender();
      scheduleLoad();
    });
    map.on("error", (event) => console.error("[NEXUS MapLibre]", event.error));

    return () => {
      disposed = true;
      if (timer) clearTimeout(timer);
      if (frame !== null) cancelAnimationFrame(frame);
      controllerRef.current?.abort();
      impactAbort.abort();
      pins?.destroy();
      overlay?.destroy();
      vehicles?.destroy();
      vehiclesRef.current = null;
      eventPinsRef.current = null;
      requestIdRef.current += 1;
      toggleZoneRef.current = () => {};
      redrawRef.current = () => {};
      publicationAbort.abort();
      if(publicationTimer)clearInterval(publicationTimer);
      choosePublicationRef.current=()=>{};
      window.removeEventListener("hashchange",applyScenario);
      clearScenarioRef.current=()=>{};
      sizeObserver.disconnect();
      map.remove();
      if (mapRef.current === map) mapRef.current = null;
    };
  }, []);

  function updateVehicleSettings(next: VehicleSettings) {
    vehicleSettingsRef.current = next;
    setVehicleSettings(next);
    vehiclesRef.current?.setSettings(next);
  }

  return (
    <div className="nexus-map flex h-full w-full min-w-0 flex-col gap-0 bg-slate-950 md:flex-row">
      <div className="relative min-h-[260px] min-w-0 flex-1 overflow-hidden">
      <div ref={containerRef} style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }} />
      {/* The map overlays stay inside the geographic canvas, with controls outside it. */}
            {/* La circunferencia geográfica crece al acercar zoom si está fijada. */}
      <div
        ref={circleRef}
        className={`pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-dashed ${zoneFixed ? "border-cyan-400/90" : "border-emerald-400/60"}`}
        style={{ left: "50%", top: "50%", width: 350, height: 350 }}
      />


      {eventLocation && (
        <div className="absolute inset-0 z-40 flex items-end bg-slate-950/65 backdrop-blur-[2px] sm:inset-auto sm:bottom-4 sm:right-4 sm:block sm:max-h-[calc(100%-5rem)] sm:w-[min(420px,calc(100%-2rem))] sm:overflow-y-auto sm:rounded-xl sm:bg-transparent sm:shadow-2xl sm:backdrop-blur-none">
          <EventForm
            location={eventLocation}
            segmentIds={eventSegmentIds}
            reporterName={reporterName}
            onCancel={() => setEventLocation(null)}
            onCreated={created => {
              eventPinsRef.current?.add(created);
              setEventLocation(null);
              placingEventRef.current = false;
              setPlacingEvent(false);
            }}
          />
        </div>
      )}

      {error && (
        <div className="absolute inset-x-3 top-32 z-30 rounded-lg border border-red-700 bg-red-950/95 p-3 text-xs text-red-200 shadow-xl sm:inset-x-auto sm:bottom-4 sm:right-4 sm:top-auto sm:max-w-sm">{error}</div>
      )}
      </div>
      <aside aria-label="Controles y resultados del mapa" className="min-h-0 min-w-0 max-h-[42%] overflow-y-auto overscroll-contain border-t border-slate-800 bg-slate-950 p-3 md:max-h-none md:w-[300px] md:shrink-0 md:border-l md:border-t-0 lg:w-[320px]">
        <div className="flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2"><h3 className="text-sm font-semibold text-white">Centro de operaciones</h3><a href="/operator" className="text-xs text-cyan-300 underline">Operador</a></div>
                {/* Controles táctiles: barra horizontal móvil, posiciones originales en escritorio. */}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => toggleZoneRef.current()}
          className={`min-h-11 flex-1 rounded-lg border px-3 py-2 text-xs font-semibold text-white shadow-lg sm:min-h-0  sm:text-sm ${zoneFixed
            ? "border-cyan-400 bg-cyan-900/95 hover:bg-cyan-800"
            : "border-slate-600 bg-slate-950/95 hover:bg-slate-800"}`}
        >
          {zoneFixed ? "Explorar zona" : "Fijar zona"}
        </button>
        <button
          type="button"
          onClick={() => {
            placingEventRef.current = !placingEventRef.current;
            setPlacingEvent(placingEventRef.current);
            setError(null);
          }}
          className={`min-h-11 flex-1 rounded-lg border px-3 py-2 text-xs font-semibold shadow-lg sm:min-h-0  sm:text-sm ${placingEvent
            ? "border-amber-400 bg-amber-700 text-white"
            : "border-slate-600 bg-slate-950/95 text-white hover:bg-slate-800"}`}
        >
          {placingEvent ? "Cancelar ubicación" : "+ Registrar incidente"}
        </button>
      </div>

                {(published.length>0||publicationOffline)&&<div className="min-w-0 rounded-lg border border-violet-500 bg-slate-950/95 p-2 text-xs text-white">
        <p className="font-semibold text-violet-300">Simulaciones publicadas ({published.length})</p>
        {publicationOffline&&<p className="text-amber-300">Sin sincronización; última vista disponible.</p>}
        <select aria-label="Simulación publicada" className="mt-2 w-full min-w-0 rounded bg-slate-900 p-2" value={activePublication?.event_id??""} onChange={e=>{if(e.target.value)choosePublicationRef.current(e.target.value);}}>
          <option value="">Selecciona una simulación</option>
          {published.map(x=><option key={x.event_id} value={x.event_id}>{x.title}</option>)}
        </select>
        <p className="mt-1 text-violet-300">Morado: otros escenarios independientes.</p>
      </div>}
      {scenario && <section className="min-w-0 rounded-xl border border-cyan-500 bg-slate-950/95 p-3 text-xs leading-relaxed text-white shadow-xl">
        <div className="flex items-center justify-between gap-3"><strong className="text-cyan-300">SuperIntelligence · Escenario hipotético</strong><button type="button" onClick={()=>clearScenarioRef.current()} className="rounded border border-slate-500 px-2 py-1">Ocultar</button></div>
        <p className="mt-2 text-amber-200">{activePublication?"Simulación publicada por operador: "+activePublication.title+(activePublication.historical?" · histórica":""):"Vista local no verificada por el servidor"}. No modifica calles ni representa tráfico real.</p>
        <p className="mt-2"><span className="text-green-400">Verde: ruta original</span> · <span className="text-amber-400">Ámbar: ruta posterior</span> · <span className="text-red-400">Rojo: cierre</span> · <span className="text-orange-400">Naranja: capacidad reducida</span> · <span className="text-sky-400">Azul: otro efecto</span></p>
        <p className="mt-2">Sentidos: {scenario.metrics.evaluated_directions} · Pérdidas: {scenario.metrics.lost_connections} · Recuperaciones: {scenario.metrics.recovered_connections}</p>
        <p className="mt-2">{scenarioRoutes>0?(scenario.paths?"Recorridos completos animados: "+scenarioRoutes:"Movimiento ilustrativo por tramo: "+scenarioRoutes):"Sin recorrido posterior completo disponible para animar."}</p>
        <button type="button" disabled={!scenarioRoutes} onClick={()=>updateVehicleSettings({...vehicleSettings,running:!vehicleSettings.running})} className="mt-2 rounded bg-cyan-700 px-3 py-1 disabled:opacity-40">{vehicleSettings.running?"Pausar vehículos":"Animar vehículos"}</button>
        <p className="mt-1">Enfoque: {scenario.source==="qwen"&&scenario.verified?(activePublication?"Qwen · inferencia verificada":"Qwen · dato del enlace"):"Reglas"}</p>
        {scenario.geometry.omitted>0&&<p className="text-amber-300">Vista parcial: {scenario.geometry.omitted} geometrías omitidas.</p>}
        {activePublication&&<p className="mt-1">Prioridad: {({low:"Baja",medium:"Media",high:"Alta",critical:"Crítica"} as Record<string,string>)[activePublication.priority]??activePublication.priority} · {activePublication.actions.map(action=>({monitor:"Monitorear",review_detour:"Revisar desvío",review_access:"Revisar acceso"} as Record<string,string>)[action]??action).join(", ")}</p>}

      </section>}


                {/* Simulación local: no depende del modelo ni modifica eventos reales. */}
      <div className="flex min-w-0 flex-col gap-2">
        <button
          type="button"
          onClick={() => setVehiclePanelOpen(open => !open)}
          aria-expanded={vehiclePanelOpen}
          aria-controls="nexus-vehicle-controls"
          className={`min-h-11 rounded-lg border px-3 py-2 text-xs font-semibold shadow-lg sm:min-h-0 sm:text-sm ${vehicleSettings.running
            ? "border-cyan-400 bg-cyan-950/95 text-cyan-200"
            : "border-slate-600 bg-slate-950/95 text-white"}`}
        >
          🚗 Vehículos {vehicleSettings.running ? "●" : "▸"}
        </button>
        {vehiclePanelOpen && (
          <section id="nexus-vehicle-controls" aria-label="Simulación de vehículos" className="w-full rounded-xl border border-cyan-900 bg-slate-950/95 p-3 text-white shadow-2xl">
            <p className="text-xs font-bold uppercase tracking-wider text-cyan-300">Tráfico simulado</p>
            <p className="mt-1 text-[11px] text-slate-400">Solo en tu navegador · sin tráfico real</p>
            <div className="mt-3 flex items-center justify-between gap-2 text-xs">
              <span>Vehículos</span>
              <span className="font-semibold tabular-nums">{vehicleSettings.count}</span>
            </div>
            <input
              type="range" min="1" max="50" step="1"
              aria-label="Cantidad de vehículos simulados"
              value={vehicleSettings.count}
              onChange={event => updateVehicleSettings({ ...vehicleSettings, count: Number(event.target.value) })}
              className="mt-2 w-full accent-cyan-400"
            />
            <div className="mt-3 flex items-center justify-between gap-2 text-xs">
              <span>Velocidad visual</span>
              <select
                aria-label="Velocidad de simulación"
                value={vehicleSettings.speed}
                onChange={event => updateVehicleSettings({ ...vehicleSettings, speed: Number(event.target.value) })}
                className="rounded border border-slate-700 bg-slate-900 p-2 text-base sm:text-xs"
              >
                <option value={1}>×1</option>
                <option value={2}>×2</option>
                <option value={5}>×5</option>
              </select>
            </div>
            <p className="mt-2 text-[11px] text-slate-400">
              {vehicleStats.available > 0
                ? `${vehicleStats.active} vehículos · ${vehicleStats.available} recorridos viales disponibles`
                : scenario ? "Sin recorrido posterior disponible" : "Acércate al mapa para cargar calles"}
            </p>
            <div className="mt-3 flex gap-2">
              <button
                type="button"
                disabled={vehicleStats.available === 0}
                onClick={() => updateVehicleSettings({ ...vehicleSettings, running: !vehicleSettings.running })}
                className="min-h-11 flex-1 rounded-lg bg-cyan-700 px-3 py-2 text-xs font-semibold hover:bg-cyan-600 disabled:opacity-40 sm:min-h-9"
              >
                {vehicleSettings.running ? "Pausar" : "Iniciar"}
              </button>
              <button
                type="button"
                onClick={() => vehiclesRef.current?.reset()}
                className="min-h-11 rounded-lg border border-slate-600 px-3 py-2 text-xs hover:bg-slate-800 sm:min-h-9"
              >
                Reiniciar
              </button>
            </div>
            <p className="mt-2 text-[10px] leading-relaxed text-amber-200">
              {scenario ? "Animación ilustrativa sobre los tramos posteriores evaluados; no mide demanda ni velocidad real." : "Prototipo: movimientos ficticios sobre geometrías viales. Sin semáforos ni congestión real."}
            </p>
          </section>
        )}
      </div>


                <div className="min-w-0 rounded-xl border border-slate-700 bg-slate-950/90 px-3 py-2 text-white shadow-xl sm:px-4 sm:py-3">
        <p className="text-xs font-semibold sm:text-sm">NEXUS · Chihuahua</p>
        <p className="mt-1 text-xs text-slate-400">
          {loading ? "Consultando calles..." : `${roadCount} segmentos dentro del círculo`}
        </p>
        <p className="mt-1 text-[11px] text-emerald-400">Red maestra local</p>
        {zoneFixed && (
          <p className="mt-1 text-[11px] text-cyan-300">Zona fijada · puedes hacer zoom</p>
        )}
        {zoomMessage && (
          <p className="mt-1 text-[11px] text-amber-300">Acércate para ver el detalle vial</p>
        )}
      </div>

      <div className="min-w-0 rounded-xl border border-slate-700 bg-slate-950/95 p-3 text-white shadow-2xl sm:p-4">
        <p className="text-[11px] font-semibold uppercase tracking-widest text-cyan-400">NEXUS · Operations</p>
        <h3 className="mt-1 text-xs font-semibold sm:text-sm">Estado de zona</h3>
        <div className="mt-2 grid grid-cols-3 gap-2 sm:mt-3">
          <div className="rounded-lg bg-slate-900 p-2 text-center"><p className="text-xl font-bold sm:text-2xl">{metrics.active}</p><p className="text-[10px] text-slate-400">Incidentes</p></div>
          <div className="rounded-lg bg-slate-900 p-2 text-center"><p className="text-xl font-bold text-amber-400 sm:text-2xl">{metrics.affected}</p><p className="text-[10px] text-slate-400">Tramos</p></div>
          <div className="rounded-lg bg-slate-900 p-2 text-center"><p className="text-xl font-bold text-purple-400 sm:text-2xl">{metrics.fusions}</p><p className="text-[10px] text-slate-400">Fusiones</p></div>
        </div>
        <div
          role="status"
          aria-live="polite"
          title={syncState.lastSuccessAt ? `Última sincronización: ${new Date(syncState.lastSuccessAt).toLocaleTimeString("es-MX")}` : "Esperando la primera sincronización"}
          className="mt-3 flex items-center gap-2 border-t border-slate-800 pt-2 text-[11px] text-slate-400"
        >
          <span
            aria-hidden="true"
            className={`h-1.5 w-1.5 shrink-0 rounded-full ${
              syncState.status === "connected" ? "bg-emerald-400"
                : syncState.status === "offline" ? "bg-amber-400" : "bg-slate-400"
            }`}
          />
          <span>
            {syncState.status === "connected"
              ? "Incidentes sincronizados · cada 15 s"
              : syncState.status === "offline"
                ? "Sin conexión · reintentando cada 15 s"
                : "Sincronizando incidentes..."}
          </span>
          <span className="ml-auto">{zoneFixed ? "Zona fijada" : "Exploración"}</span>
        </div>
      </div>

        </div>
      </aside>
    </div>
  );
}
