import maplibregl from "maplibre-gl";
import { getUrbanEvents, resolveUrbanEvent, type UrbanEvent } from "@/lib/api";

interface CircleMetrics { cx: number; cy: number; radius: number }
interface EventPin { marker: maplibregl.Marker; popup: maplibregl.Popup; event: UrbanEvent }

const COLORS: Record<string, string> = {
  accident: "#ef4444", flood: "#3b82f6", roadwork: "#f59e0b",
  protest: "#a855f7", fire: "#f97316", weather: "#06b6d4", other: "#64748b",
};
const ICONS: Record<string, string> = {
  accident: "!", flood: "≈", roadwork: "⚒", protest: "!", fire: "!", weather: "!", other: "i",
};

export function createEventPins(
  map: maplibregl.Map,
  getCircle: () => CircleMetrics,
  onEventsChanged: (events: UrbanEvent[]) => void,
) {
  const controller = new AbortController();
  const pins = new Map<string, EventPin>();
  let destroyed = false;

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
      if (!visible && pin.popup.isOpen()) pin.popup.remove();
    }
  }

  function upsert(event: UrbanEvent) {
    const existing = pins.get(event.id);
    if (existing) {
      existing.event = event;
      if (event.status !== "active") existing.popup.remove();
      return;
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
    content.append(title, details, description, source, button, feedback);

    const popup = new maplibregl.Popup({ offset: 28, closeButton: true }).setDOMContent(content);
    const marker = new maplibregl.Marker({ element: el, anchor: "bottom" })
      .setLngLat([longitude, latitude]).addTo(map);
    el.addEventListener("click", e => {
      e.stopPropagation();
      if (pins.get(event.id)?.event.status === "active") {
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
        upsert(resolved);
        popup.remove();
        notify();
        refresh();
      } catch (error) {
        feedback.textContent = error instanceof Error ? error.message : "No se pudo resolver";
        button.disabled = false;
        button.textContent = "Reintentar";
      }
    });
    pins.set(event.id, { marker, popup, event });
  }

  void getUrbanEvents(controller.signal)
    .then(events => {
      if (destroyed) return;
      for (const event of events) upsert(event);
      notify();
      refresh();
    })
    .catch(error => {
      if (!controller.signal.aborted) console.error("[NEXUS Events]", error);
    });

  return {
    refresh,
    add(event: UrbanEvent) {
      if (destroyed) return;
      upsert(event);
      notify();
      refresh();
    },
    destroy() {
      destroyed = true;
      controller.abort();
      for (const pin of pins.values()) {
        pin.popup.remove();
        pin.marker.remove();
      }
      pins.clear();
    },
  };
}
