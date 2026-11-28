const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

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
