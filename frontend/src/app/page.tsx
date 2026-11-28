
"use client";

import { useEffect, useState } from "react";

import UrbanMap from "@/features/map/UrbanMap";
import { getCoreHealth, getUrbanEvents } from "@/lib/api";

type ConnectionStatus = "checking" | "online" | "offline";

export default function Home() {
  const [coreStatus, setCoreStatus] =
    useState<ConnectionStatus>("checking");

  const [counts, setCounts] = useState({ total: 0, active: 0, simulations: 0 });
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

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100">
      {/* Encabezado */}
      <header className="flex items-center justify-between border-b border-slate-800 px-6 py-5 md:px-8">
        <div>
          <h1 className="text-2xl font-bold tracking-[0.2em]">
            NEXUS
          </h1>

          <p className="mt-1 text-xs text-slate-400">
            Urban Intelligence Engine
          </p>
        </div>

        {/* Estado de conexión */}
        <div className="flex items-center gap-3 rounded-lg border border-slate-800 bg-slate-900 px-4 py-2">
          <span
            className={`h-2.5 w-2.5 rounded-full ${currentStatus.color}`}
          />

          <span className="text-sm text-slate-300">
            {currentStatus.label}
          </span>
        </div>
      </header>

      {/* Centro de operaciones */}
      <section className="space-y-6 p-6 md:p-8">
        <div>
          <h2 className="text-xl font-semibold">
            Centro de operaciones
          </h2>

          <p className="mt-1 text-sm text-slate-400">
            Chihuahua, México · Monitoreo urbano
          </p>
        </div>

        {/* Indicadores generales */}
        <div className="grid gap-4 md:grid-cols-3">
          {modules.map((module) => (
            <div
              key={module.name}
              className="rounded-xl border border-slate-800 bg-slate-900 p-6"
            >
              <p className="text-sm text-slate-400">
                {module.name}
              </p>

              <p className="mt-3 text-3xl font-semibold">
                {module.value}
              </p>
            </div>
          ))}
        </div>

        {/* Visualización geográfica */}
        <div className="relative h-[550px] overflow-hidden rounded-xl border border-slate-800 bg-slate-900">
          <UrbanMap />
        </div>
      </section>
    </main>
  );
}
