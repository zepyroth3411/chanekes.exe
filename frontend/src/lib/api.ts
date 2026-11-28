export async function getRoads(signal?: AbortSignal) {
  const response = await fetch("/api/roads", {
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw new Error(
      `NEXUS Core respondió HTTP ${response.status}`
    );
  }

  const data = await response.json();

  if (
    data.type !== "FeatureCollection" ||
    !Array.isArray(data.features)
  ) {
    throw new Error("GeoJSON inválido");
  }

  return data;
}

export interface CoreHealth {
  status: string;
  service?: string;
}

export async function getCoreHealth(): Promise<CoreHealth> {
  const response = await fetch("/api/health", {
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`Core respondió HTTP ${response.status}`);
  }

  return response.json();
}


export type RoadStatus = "normal" | "congested" | "blocked";

export interface RoadStatusResponse {
  segment_id: string;
  name: string;
  status: RoadStatus;
  is_simulated: boolean;
  message: string;
}

export async function updateRoadStatus(
  segmentId: string,
  status: RoadStatus,
  isSimulated = true
): Promise<RoadStatusResponse> {
  const response = await fetch(
    `/api/roads/${encodeURIComponent(segmentId)}/status`,
    {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        status,
        is_simulated: isSimulated,
      }),
    }
  );

  if (!response.ok) {
    const error = await response
      .json()
      .catch(() => null);

    throw new Error(
      error?.detail ??
        `No se pudo actualizar el segmento (HTTP ${response.status})`
    );
  }

  return response.json();
}

export interface RoadViewportBounds {
  west: number;
  south: number;
  east: number;
  north: number;
}

export interface RoadFeatureCollection {
  type: "FeatureCollection";
  features: Array<{
    type: "Feature";
    id?: string;
    properties: {
      segment_id: string;
      name?: string;
      status?: "normal" | "congested" | "blocked";
      [key: string]: unknown;
    };
    geometry: {
      type: string;
      coordinates: unknown;
    };
  }>;
}

export async function getRoadsInViewport(
  bounds: RoadViewportBounds,
  signal?: AbortSignal,
): Promise<RoadFeatureCollection> {
  const params = new URLSearchParams({
    west: String(bounds.west),
    south: String(bounds.south),
    east: String(bounds.east),
    north: String(bounds.north),
  });

  const response = await fetch(
    `/api/roads/viewport?${params.toString()}`,
    {
      cache: "no-store",
      signal,
    },
  );

  if (!response.ok) {
    throw new Error(
      `No se pudieron cargar las calles (HTTP ${response.status})`,
    );
  }

  const data: RoadFeatureCollection = await response.json();

  if (
    data.type !== "FeatureCollection" ||
    !Array.isArray(data.features)
  ) {
    throw new Error("Respuesta GeoJSON inválida");
  }

  return data;
}

export interface VehicleDirectedEdge {
  segment_id: string;
  u: string;
  v: string;
  length_m: number;
  coordinates: [number, number][];
  geometry_approximate: boolean;
}
export interface VehicleDirectedNetwork {
  network_id: string;
  scope: string;
  edges: VehicleDirectedEdge[];
  edge_count: number;
}

export async function getVehicleNetwork(
  bounds: RoadViewportBounds,
  signal?: AbortSignal,
): Promise<VehicleDirectedNetwork> {
  const params = new URLSearchParams(Object.entries(bounds).map(([key, value]) => [key, String(value)]));
  const response = await fetch(`/api/roads/vehicle-network?${params}`, {
    cache: "no-store", signal,
  });
  if (!response.ok) throw new Error(`Red dirigida no disponible (HTTP ${response.status})`);
  const data = await response.json() as VehicleDirectedNetwork;
  if (!Array.isArray(data.edges) || data.scope !== "directed_viewport_only") {
    throw new Error("Contrato de red dirigida inválido");
  }
  return data;
}

export type EventCategory = "accident" | "flood" | "roadwork" | "protest" | "fire" | "weather" | "other";
export type EventSeverity = "low" | "medium" | "high" | "critical";
export type EventSource = "manual" | "simulation" | "external";
export type EventStatus = "active" | "resolved";

export interface EventLocation {
  latitude: number;
  longitude: number;
  address?: string | null;
  segment_ids: string[];
}

export interface UrbanEventCreate {
  title: string;
  reporter_name?: string | null;
  description?: string | null;
  category: EventCategory;
  severity: EventSeverity;
  source: EventSource;
  location: EventLocation;
  impact_radius_m?: number;
}

export interface UrbanEvent extends UrbanEventCreate {
  id: string;
  status: EventStatus;
  impact_radius_m: number;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface EventImpactResponse {
  event_id: string;
  impact_radius_m: number;
  manual_segment_ids: string[];
  affected_segment_ids: string[];
  affected_count: number;
}

async function eventJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { cache: "no-store", ...init });
  if (!response.ok) {
    const body: { detail?: string } | null = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `NEXUS Core respondió HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

export function getUrbanEvents(signal?: AbortSignal): Promise<UrbanEvent[]> {
  return eventJson<UrbanEvent[]>("/api/events", { signal });
}

export function createUrbanEvent(event: UrbanEventCreate): Promise<UrbanEvent> {
  let visitorId: string;
  try {
    visitorId = window.localStorage.getItem("nexus:visitor-id") || crypto.randomUUID();
    window.localStorage.setItem("nexus:visitor-id", visitorId);
  } catch {
    visitorId = crypto.randomUUID();
  }
  return eventJson<UrbanEvent>("/api/events/public", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...event, visitor_id: visitorId }),
  });
}

export function resolveUrbanEvent(id: string): Promise<UrbanEvent> {
  return eventJson<UrbanEvent>(`/api/events/${encodeURIComponent(id)}/resolve`, { method: "PATCH" });
}

export function calculateEventImpact(id: string, signal?: AbortSignal): Promise<EventImpactResponse> {
  return eventJson<EventImpactResponse>(
    `/api/events/${encodeURIComponent(id)}/impact`,
    { method: "POST", signal },
  );
}

export interface PresenceSummary { online: number; window_seconds: number }

export async function heartbeatPresence(visitorId: string): Promise<PresenceSummary> {
  return eventJson<PresenceSummary>("/api/presence", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ visitor_id: visitorId }),
  });
}
