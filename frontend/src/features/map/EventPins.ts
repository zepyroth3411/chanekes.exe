import maplibregl from "maplibre-gl";
import { getUrbanEvents, resolveUrbanEvent, type UrbanEvent } from "@/lib/api";

interface CircleMetrics { cx: number; cy: number; radius: number }
interface EventPin { marker: maplibregl.Marker; popup: maplibregl.Popup; preview: maplibregl.Popup; event: UrbanEvent }
export type EventSyncStatus = "connecting" | "connected" | "offline";
export interface EventSyncState {
  status: EventSyncStatus;
  lastSuccessAt: number | null;
}
const POLL_INTERVAL_MS = 15_000;

// Canonical snapshots prevent needless map redraws and keep UI positioning intact.
function snapshot(events: UrbanEvent[]): string {
  return JSON.stringify([...events].sort((a, b) => a.id.localeCompare(b.id)));
}

const COLORS: Record<string, string> = {
  accident: "#ef4444", flood: "#3b82f6", roadwork: "#f59e0b",
  protest: "#a855f7", fire: "#f97316", weather: "#06b6d4", other: "#64748b",
};
const CATEGORY_LABELS: Record<string, string> = {
  accident: "Accidente", flood: "Inundación", roadwork: "Obra vial",
  protest: "Manifestación", fire: "Incendio", weather: "Clima", other: "Otro",
};
const SEVERITY_LABELS: Record<string, string> = {
  low: "Baja", medium: "Media", high: "Alta", critical: "Crítica",
};

const ICONS: Record<string, string> = {
  accident: "!", flood: "≈", roadwork: "⚒", protest: "!", fire: "!", weather: "!", other: "i",
};

export function createEventPins(
  map: maplibregl.Map,
  getCircle: () => CircleMetrics,
  onEventsChanged: (events: UrbanEvent[]) => void,
  onSyncState: (state: EventSyncState) => void,
) {
  const controller = new AbortController();
  const pins = new Map<string, EventPin>();
  let destroyed = false;
  let polling = false;
  let currentSnapshot: string | null = null;
  let mutationEpoch = 0;
  let lastSuccessAt: number | null = null;

  function report(status: EventSyncStatus) {
    if (!destroyed) onSyncState({ status, lastSuccessAt });
  }

  function removePin(id: string) {
    const pin = pins.get(id);
    if (!pin) return;
    pin.popup.remove();
    pin.preview.remove();
    pin.marker.remove();
    pins.delete(id);
  }

  function notify() {
    if (destroyed) return;
    onEventsChanged([...pins.values()].map(pin => pin.event));
    window.dispatchEvent(new Event("nexus:events-changed"));
  }

  function refresh() {
    if (destroyed) return;
    const { cx, cy, radius } = getCircle();
    for (const pin of pins.values()) {
      const point = map.project([pin.event.location.longitude, pin.event.location.latitude]);
      const visible = pin.event.status === "active"
        && Math.hypot(point.x - cx, point.y - cy) <= Math.max(0, radius - 20);
      pin.marker.getElement().style.display = visible ? "flex" : "none";
      if (!visible) {
        if (pin.popup.isOpen()) pin.popup.remove();
        if (pin.preview.isOpen()) pin.preview.remove();
      }
    }
  }

  function upsert(event: UrbanEvent) {
    const existing = pins.get(event.id);
    if (existing) {
      if (JSON.stringify(existing.event) === JSON.stringify(event)) return;
      // Recreate modified pins so their coordinates, labels and actions stay current.
      removePin(event.id);
    }
    const { latitude, longitude } = event.location;
    if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) return;

    const color = COLORS[event.category] ?? COLORS.other;
    const icon = ICONS[event.category] ?? ICONS.other;
    const el = document.createElement("button");
    el.type = "button";
    el.title = event.title;
    el.setAttribute("aria-label", `Ver incidente: ${event.title}`);
    el.style.cssText = "width:32px;height:38px;border:0;background:transparent;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0";
    el.innerHTML = `<svg width="32" height="38" viewBox="0 0 32 38" xmlns="http://www.w3.org/2000/svg"><path d="M16 1 C7 1 2 7 2 16 C2 25 16 37 16 37 C16 37 30 25 30 16 C30 7 25 1 16 1Z" fill="${color}" stroke="white" stroke-width="2"/><circle cx="16" cy="15" r="10" fill="rgba(0,0,0,.18)"/><text x="16" y="20" text-anchor="middle" font-size="16" font-weight="bold" fill="white">${icon}</text></svg>`;

    const content = document.createElement("div");
    content.style.cssText = "min-width:205px;max-width:270px;color:#0f172a;font-family:sans-serif";
    const title = document.createElement("strong");
    title.textContent = event.title;
    const details = document.createElement("p");
    details.style.margin = "6px 0";
    details.textContent = `${event.category} · ${event.severity} · ${event.impact_radius_m ?? 0} m`;
    const reporter = document.createElement("p");
    reporter.style.cssText = "margin:6px 0;font-size:12px;font-weight:600;color:#0f766e";
    reporter.textContent = `Reportado por: ${event.reporter_name || "Usuario anterior"}`;
    const description = document.createElement("p");
    description.textContent = event.description ?? "Sin descripción";
    const source = document.createElement("small");
    source.textContent = event.source === "simulation" ? "Simulación" : `Origen: ${event.source}`;
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "Resolver incidente";
    button.style.cssText = "display:block;margin-top:12px;padding:7px 10px;border:0;border-radius:6px;color:white;background:#0f766e;cursor:pointer";
    const feedback = document.createElement("small");
    feedback.style.cssText = "display:block;margin-top:4px;color:#b91c1c";
    content.append(title, reporter, details, description, source, button, feedback);

    const popup = new maplibregl.Popup({ offset: 28, closeButton: true }).setDOMContent(content);
    const quick = document.createElement("div");
    quick.style.cssText = "color:#0f172a;font-family:system-ui,sans-serif;min-width:175px;max-width:230px";
    const quickTitle = document.createElement("strong");
    quickTitle.style.cssText = "display:block;font-size:13px;line-height:1.3";
    quickTitle.textContent = event.title;
    const quickReporter = document.createElement("p");
    quickReporter.style.cssText = "margin:6px 0 3px;font-size:12px;color:#0f766e;font-weight:600";
    quickReporter.textContent = `Reportado por: ${event.reporter_name || "Usuario anterior"}`;
    const quickSummary = document.createElement("p");
    quickSummary.style.cssText = "margin:0;font-size:11px;color:#475569";
    quickSummary.textContent = `${CATEGORY_LABELS[event.category] ?? "Otro"} · ${SEVERITY_LABELS[event.severity] ?? event.severity} · ${event.impact_radius_m ?? 0} m`;
    const quickDescription = document.createElement("p");
    quickDescription.style.cssText = "margin:6px 0 0;font-size:11px;line-height:1.4;overflow-wrap:anywhere";
    quickDescription.textContent = event.description
      ? (event.description.length > 110 ? `${event.description.slice(0, 110)}…` : event.description)
      : "Sin descripción";
    const quickHint = document.createElement("small");
    quickHint.style.cssText = "display:block;margin-top:6px;color:#64748b";
    quickHint.textContent = "Haz clic para ver más";
    quick.append(quickTitle, quickReporter, quickSummary, quickDescription, quickHint);
    const preview = new maplibregl.Popup({ offset: 26, closeButton: false, closeOnClick: true, className: "nexus-incident-preview" })
      .setDOMContent(quick);
    const hoverAllowed = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
    if (hoverAllowed) {
      el.addEventListener("pointerenter", () => {
        if (!destroyed && pins.get(event.id)?.event.status === "active" && !popup.isOpen()) {
          preview.setLngLat([longitude, latitude]).addTo(map);
        }
      });
      el.addEventListener("pointerleave", () => preview.remove());
      el.addEventListener("focus", () => {
        if (!destroyed && pins.get(event.id)?.event.status === "active" && !popup.isOpen()) {
          preview.setLngLat([longitude, latitude]).addTo(map);
        }
      });
      el.addEventListener("blur", () => preview.remove());
    }

    const marker = new maplibregl.Marker({ element: el, anchor: "bottom" })
      .setLngLat([longitude, latitude]).addTo(map);
    el.addEventListener("click", e => {
      e.stopPropagation();
      if (pins.get(event.id)?.event.status === "active") {
        preview.remove();
        popup.setLngLat([longitude, latitude]).addTo(map);
      }
    });
    button.addEventListener("click", async () => {
      if (button.disabled) return;
      button.disabled = true;
      button.textContent = "Resolviendo...";
      try {
        const resolved = await resolveUrbanEvent(event.id);
        if (destroyed) return;
        mutationEpoch++;
        upsert(resolved);
        popup.remove();
        currentSnapshot = snapshot([...pins.values()].map(pin => pin.event));
        notify();
        refresh();
      } catch (error) {
        feedback.textContent = error instanceof Error ? error.message : "No se pudo resolver";
        button.disabled = false;
        button.textContent = "Reintentar";
      }
    });
    pins.set(event.id, { marker, popup, preview, event });
  }

  async function syncEvents() {
    if (destroyed || polling || document.visibilityState === "hidden") return;
    polling = true;
    const requestedAtEpoch = mutationEpoch;
    try {
      const events = await getUrbanEvents(controller.signal);
      if (destroyed || requestedAtEpoch !== mutationEpoch) return;
      const nextSnapshot = snapshot(events);
      if (nextSnapshot !== currentSnapshot) {
        const incomingIds = new Set(events.map(event => event.id));
        for (const id of [...pins.keys()]) {
          if (!incomingIds.has(id)) removePin(id);
        }
        for (const event of events) upsert(event);
        currentSnapshot = nextSnapshot;
        notify();
        refresh();
      }
      lastSuccessAt = Date.now();
      report("connected");
    } catch (error) {
      if (!destroyed && !controller.signal.aborted) {
        console.error("[NEXUS Events] Error de sincronización:", error);
        report("offline");
      }
    } finally {
      polling = false;
    }
  }

  function onVisible() {
    if (document.visibilityState === "visible") void syncEvents();
  }
  document.addEventListener("visibilitychange", onVisible);
  const interval = window.setInterval(() => void syncEvents(), POLL_INTERVAL_MS);
  report("connecting");
  void syncEvents();

  return {
    refresh,
    add(event: UrbanEvent) {
      if (destroyed) return;
      mutationEpoch++;
      upsert(event);
      currentSnapshot = snapshot([...pins.values()].map(pin => pin.event));
      notify();
      refresh();
      // Reconcile after the local write reaches the shared Core.
      void syncEvents();
    },
    destroy() {
      destroyed = true;
      controller.abort();
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", onVisible);
      for (const pin of pins.values()) {
        pin.popup.remove();
        pin.preview.remove();
        pin.marker.remove();
      }
      pins.clear();
    },
  };
}
