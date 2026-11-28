import maplibregl from "maplibre-gl";
import { getUrbanEvents, type UrbanEvent } from "@/lib/api";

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

  // Keep a single incident card open across hover and click interactions.
  function closeOtherCards(exceptId: string) {
    for (const [id, pin] of pins) {
      if (id === exceptId) {
        pin.preview.remove();
      } else {
        pin.popup.remove();
        pin.preview.remove();
      }
    }
  }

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

    function element<K extends keyof HTMLElementTagNameMap>(
      tag: K, className: string, text?: string,
    ): HTMLElementTagNameMap[K] {
      const node = document.createElement(tag);
      node.className = className;
      if (text !== undefined) node.textContent = text;
      return node;
    }

    const category = CATEGORY_LABELS[event.category] ?? "Otro";
    const severity = SEVERITY_LABELS[event.severity] ?? event.severity;
    const reporterName = event.reporter_name?.trim() || "Usuario anterior";
    const createdAt = new Date(event.created_at);
    const dateText = Number.isFinite(createdAt.getTime())
      ? createdAt.toLocaleString("es-MX", { dateStyle: "medium", timeStyle: "short" })
      : "Fecha no disponible";

    const content = element("article", "nexus-incident-card");
    const header = element("div", "nexus-incident-card__header");
    const eyebrow = element("div", "nexus-incident-card__eyebrow");
    const dot = element("span", "nexus-incident-card__dot");
    dot.style.backgroundColor = color;
    eyebrow.append(dot, element("span", "", category.toUpperCase()));
    const status = element("span", "nexus-incident-card__status",
      event.status === "active" ? "ACTIVO" : "RESUELTO");
    header.append(eyebrow, status);

    const title = element("h3", "nexus-incident-card__title", event.title);
    const meta = element("div", "nexus-incident-card__meta");
    meta.append(
      element("span", "nexus-incident-card__chip", `Severidad ${severity.toLowerCase()}`),
      element("span", "nexus-incident-card__chip", `Radio ${event.impact_radius_m ?? 0} m`),
    );
    const description = element("p", "nexus-incident-card__description",
      event.description?.trim() || "Sin descripción adicional.");
    const footer = element("div", "nexus-incident-card__footer");
    const reporter = element("div", "nexus-incident-card__reporter");
    const avatar = element("span", "nexus-incident-card__avatar", reporterName.charAt(0).toUpperCase());
    const byline = element("div", "nexus-incident-card__byline");
    byline.append(
      element("span", "nexus-incident-card__small", "Reportado por"),
      element("strong", "nexus-incident-card__name", reporterName),
    );
    reporter.append(avatar, byline);
    footer.append(reporter, element("time", "nexus-incident-card__time", dateText));
    const note = element("div", "nexus-incident-card__note", event.source === "simulation"
      ? "Escenario simulado · No representa tráfico en tiempo real"
      : `Origen del registro: ${event.source}`);
    content.append(header, title, meta, description, footer, note);
    const popup = new maplibregl.Popup({
      offset: 29, closeButton: true, className: "nexus-incident-popup", maxWidth: "340px",
    }).setDOMContent(content);

    const quick = element("div", "nexus-incident-card nexus-incident-card--preview");
    const quickTop = element("div", "nexus-incident-card__eyebrow");
    const quickDot = element("span", "nexus-incident-card__dot");
    quickDot.style.backgroundColor = color;
    quickTop.append(quickDot, element("span", "", category.toUpperCase()));
    quick.append(
      quickTop,
      element("h3", "nexus-incident-card__title", event.title),
      element("p", "nexus-incident-card__preview-byline",
        `Por ${reporterName} · ${severity.toLowerCase()} · ${event.impact_radius_m ?? 0} m`),
      element("p", "nexus-incident-card__preview-description",
        event.description?.trim()
          ? (event.description.trim().length > 105
            ? `${event.description.trim().slice(0, 105)}…`
            : event.description.trim())
          : "Sin descripción adicional."),
      element("span", "nexus-incident-card__hint", "Clic para ver detalles"),
    );
    const preview = new maplibregl.Popup({
      offset: 26, closeButton: false, closeOnClick: true,
      className: "nexus-incident-popup nexus-incident-popup--preview", maxWidth: "270px",
    }).setDOMContent(quick);

    const hoverAllowed = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
    function showPreview() {
      if (destroyed || pins.get(event.id)?.event.status !== "active" || popup.isOpen()) return;
      closeOtherCards(event.id);
      preview.setLngLat([longitude, latitude]).addTo(map);
    }
    if (hoverAllowed) {
      el.addEventListener("pointerenter", showPreview);
      el.addEventListener("pointerleave", () => preview.remove());
      el.addEventListener("focus", showPreview);
      el.addEventListener("blur", () => preview.remove());
    }

    const marker = new maplibregl.Marker({ element: el, anchor: "bottom" })
      .setLngLat([longitude, latitude]).addTo(map);
    el.addEventListener("click", e => {
      e.stopPropagation();
      if (pins.get(event.id)?.event.status !== "active") return;
      closeOtherCards(event.id);
      popup.setLngLat([longitude, latitude]).addTo(map);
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
