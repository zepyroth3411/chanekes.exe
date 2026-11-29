
"use client";

import { useEffect, useState } from "react";

import UrbanMap from "@/features/map/UrbanMap";
import { getCoreHealth, getUrbanEvents, heartbeatPresence } from "@/lib/api";

type ConnectionStatus = "checking" | "online" | "offline";

export default function Home() {
  const [coreStatus, setCoreStatus] =
    useState<ConnectionStatus>("checking");

  const [counts, setCounts] = useState({ total: 0, active: 0, simulations: 0 });
  const [online, setOnline] = useState<number | null>(null);
  const [visitorName, setVisitorName] = useState<string | null>(null);
  const [draftName, setDraftName] = useState("");

  useEffect(() => {
    let active = true;
    // Restore the browser's preferred nickname after hydration.
    queueMicrotask(() => {
      if (!active) return;
      try {
        const name = window.localStorage.getItem("nexus:visitor-name");
        if (name && name.trim().length >= 2) setVisitorName(name.trim());
      } catch {
        // Browsers with disabled local storage can still enter a temporary name.
      }
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    let visitorId: string;
    try {
      visitorId = window.localStorage.getItem("nexus:visitor-id") || crypto.randomUUID();
      window.localStorage.setItem("nexus:visitor-id", visitorId);
    } catch {
      visitorId = crypto.randomUUID();
    }

    async function beat() {
      if (document.visibilityState !== "visible") return;
      try {
        const result = await heartbeatPresence(visitorId);
        if (active) setOnline(result.online);
      } catch {
        if (active) setOnline(null);
      }
    }

    function onVisibility() {
      if (document.visibilityState === "visible") void beat();
    }
    void beat();
    const interval = window.setInterval(() => void beat(), 20_000);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      active = false;
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);
  const modules = [
    { name: "Eventos registrados", value: counts.total },
    { name: "Incidentes activos", value: counts.active },
    { name: "Simulaciones", value: counts.simulations },
  ];

  // Comprobar periódicamente el estado de NEXUS Core
  useEffect(() => {
    let active = true;

    async function checkCore() {
      try {
        const result = await getCoreHealth();

        if (!active) return;

        setCoreStatus(
          result.status === "ok" ? "online" : "offline"
        );
      } catch (error) {
        if (!active) return;

        console.error("[NEXUS] Core no disponible:", error);
        setCoreStatus("offline");
      }
    }

    async function checkEvents() {
      try {
        const events = await getUrbanEvents();
        if (!active) return;
        setCounts({
          total: events.length,
          active: events.filter(event => event.status === "active").length,
          simulations: events.filter(event => event.source === "simulation").length,
        });
      } catch (error) {
        if (active) console.error("[NEXUS] No se pudieron cargar indicadores:", error);
      }
    }

    void checkCore();
    void checkEvents();

    const interval = window.setInterval(() => {
      void checkCore();
      void checkEvents();
    }, 15000);
    window.addEventListener("nexus:events-changed", checkEvents);

    return () => {
      active = false;
      window.clearInterval(interval);
      window.removeEventListener("nexus:events-changed", checkEvents);
    };
  }, []);

  const statusConfig = {
    checking: {
      label: "Conectando...",
      color: "bg-yellow-400",
    },
    online: {
      label: "Core conectado",
      color: "bg-green-400",
    },
    offline: {
      label: "Core desconectado",
      color: "bg-red-400",
    },
  };

  const currentStatus = statusConfig[coreStatus];

  function saveVisitorName() {
    const name = draftName.trim().replace(/\s+/g, " ");
    if (name.length < 2 || name.length > 40 || /[<>\x00-\x1f]/.test(name)) return;
    try {
      window.localStorage.setItem("nexus:visitor-name", name);
    } catch {
      // Keep this identity in memory when local storage is disabled.
    }
    setVisitorName(name);
  }

  return (
    <main className="min-h-screen min-w-0 overflow-x-hidden bg-slate-950 text-slate-100">
      {/* Encabezado */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-4 py-4 sm:px-6 md:px-8">
        <div>
          <h1 className="text-xl font-bold tracking-[0.16em] sm:text-2xl sm:tracking-[0.2em]">
            NEXUS
          </h1>

          <p className="mt-1 text-xs text-slate-400">
            Urban Intelligence Engine
          </p>
        </div>

        {/* Estado de conexión */}
        <div className="flex min-w-0 items-center gap-2 rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 sm:gap-3 sm:px-4">
          <span
            className={`h-2.5 w-2.5 rounded-full ${currentStatus.color}`}
          />

          <span className="text-xs whitespace-nowrap text-slate-300 sm:text-sm">
            {currentStatus.label}
          </span>
          <span className="ml-1 whitespace-nowrap border-l border-slate-700 pl-2 text-[11px] text-cyan-300 sm:ml-2 sm:pl-3 sm:text-xs">
            {online === null ? "Conectados: —" : `Conectados: ${online}`}
          </span>
        </div>
      </header>

      {/* Centro de operaciones */}
      <section className="space-y-4 p-3 sm:space-y-6 sm:p-6 md:p-8">
        <div>
          <h2 className="text-xl font-semibold">
            Centro de operaciones
          </h2>

          <p className="mt-1 text-sm text-slate-400">
            Chihuahua, México · Monitoreo urbano
          </p>
        </div>

        {/* Indicadores generales */}
        <div className="grid grid-cols-3 gap-2 sm:gap-4">
          {modules.map((module) => (
            <div
              key={module.name}
              className="min-w-0 rounded-xl border border-slate-800 bg-slate-900 p-3 sm:p-6"
            >
              <p className="text-[11px] leading-tight text-slate-400 sm:text-sm">
                {module.name}
              </p>

              <p className="mt-2 text-2xl font-semibold sm:mt-3 sm:text-3xl">
                {module.value}
              </p>
            </div>
          ))}
        </div>

        {/* Visualización geográfica */}
        <div className="relative h-[min(86svh,820px)] min-h-[620px] overflow-hidden rounded-xl border border-slate-800 bg-slate-900 md:h-[min(78svh,760px)] md:min-h-[550px]">
          <UrbanMap reporterName={visitorName ?? ""} />
        </div>
      </section>
      {visitorName === null && (
        <div className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-slate-950/90 p-4 backdrop-blur-sm">
          <form onSubmit={event => { event.preventDefault(); saveVisitorName(); }}
            className="w-full max-w-sm max-h-[90dvh] overflow-y-auto rounded-2xl border border-cyan-800 bg-slate-900 p-5 text-white shadow-2xl sm:p-6">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-300">NEXUS · Chihuahua</p>
            <h2 className="mt-3 text-xl font-semibold">¿Cómo te llamas?</h2>
            <p className="mt-2 text-sm text-slate-400">Usaremos este nombre para identificar los incidentes que reportes. No necesitas crear una cuenta.</p>
            <label htmlFor="nexus-visitor-name" className="mt-5 block text-xs text-slate-300">Nombre o apodo</label>
            <input id="nexus-visitor-name" autoFocus minLength={2} maxLength={40} required
              value={draftName} onChange={event => setDraftName(event.target.value)}
              placeholder="Ej. Brandon" autoComplete="nickname"
              className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-3 text-base outline-none focus:border-cyan-400" />
            <button type="submit" disabled={draftName.trim().length < 2}
              className="mt-4 w-full rounded-lg bg-cyan-700 px-4 py-3 text-sm font-semibold hover:bg-cyan-600 disabled:opacity-50">
              Entrar a NEXUS
            </button>
            <p className="mt-3 text-[11px] text-slate-500">El nombre aparecerá públicamente en tus reportes. No uses datos privados.</p>
          </form>
        </div>
      )}
    </main>
  );
}
