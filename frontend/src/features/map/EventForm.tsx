"use client";

import { useState, type FormEvent } from "react";
import {
  createUrbanEvent, type EventCategory, type EventSeverity,
  type UrbanEvent,
} from "@/lib/api";

interface Props {
  location: { latitude: number; longitude: number };
  segmentIds: string[];
  reporterName: string;
  onCancel: () => void;
  onCreated: (event: UrbanEvent) => void;
}
const CATEGORIES: { value: EventCategory; label: string }[] = [
  { value: "accident", label: "Accidente" }, { value: "flood", label: "Inundación" },
  { value: "roadwork", label: "Obra vial" }, { value: "protest", label: "Manifestación" },
  { value: "fire", label: "Incendio" }, { value: "weather", label: "Clima" },
  { value: "other", label: "Otro" },
];

export default function EventForm({ location, segmentIds, reporterName, onCancel, onCreated }: Props) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState<EventCategory>("accident");
  const [severity, setSeverity] = useState<EventSeverity>("medium");
  const [impactRadius, setImpactRadius] = useState(50);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (saving || !title.trim()) return;
    setSaving(true);
    setError(null);
    try {
      const created = await createUrbanEvent({
        title: title.trim(), reporter_name: reporterName.trim() || null, description: description.trim() || null,
        category, severity, source: "simulation",
        impact_radius_m: impactRadius,
        location: { ...location, address: null, segment_ids: segmentIds },
      });
      onCreated(created);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo crear el incidente");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={e => void submit(e)} className="w-full max-h-full space-y-3 overflow-y-auto overscroll-contain rounded-t-2xl border border-cyan-800 bg-slate-950/98 p-4 pb-[max(1rem,env(safe-area-inset-bottom))] text-white shadow-2xl [-webkit-overflow-scrolling:touch] sm:max-h-none sm:rounded-xl sm:pb-4">
      <div className="flex items-center justify-between">
        <div><p className="text-[11px] font-semibold uppercase tracking-widest text-cyan-400">NEXUS · Simulación</p>
          <h3 className="text-base font-semibold">Registrar incidente</h3></div>
        <button type="button" onClick={onCancel} className="flex min-h-11 min-w-11 items-center justify-center text-xl text-slate-400 hover:text-white sm:min-h-0 sm:min-w-0 sm:text-base" aria-label="Cerrar">✕</button>
      </div>
      <p className="text-[11px] text-cyan-300">Reportado por: {reporterName || "Anónimo"}</p>
      <label className="block text-xs">Título
        <input required minLength={3} maxLength={150} value={title} onChange={e => setTitle(e.target.value)}
          placeholder="Ej. Choque en Teófilo Borunda" className="mt-1 w-full rounded border border-slate-700 bg-slate-900 p-3 text-base sm:p-2 sm:text-sm" />
      </label>
      <label className="block text-xs">Descripción
        <textarea value={description} maxLength={2000} onChange={e => setDescription(e.target.value)}
          rows={2} className="mt-1 w-full rounded border border-slate-700 bg-slate-900 p-3 text-base sm:p-2 sm:text-sm" />
      </label>
      <div className="grid grid-cols-2 gap-3">
        <label className="text-xs">Categoría
          <select value={category} onChange={e => setCategory(e.target.value as EventCategory)}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-900 p-3 text-base sm:p-2 sm:text-sm">
            {CATEGORIES.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
        </label>
        <label className="text-xs">Severidad
          <select value={severity} onChange={e => setSeverity(e.target.value as EventSeverity)}
            className="mt-1 w-full rounded border border-slate-700 bg-slate-900 p-3 text-base sm:p-2 sm:text-sm">
            <option value="low">Baja</option><option value="medium">Media</option>
            <option value="high">Alta</option><option value="critical">Crítica</option>
          </select>
        </label>
      </div>
      <label className="block text-xs">Radio de influencia (metros)
        <select value={impactRadius} onChange={e => setImpactRadius(Number(e.target.value))}
          className="mt-1 w-full rounded border border-slate-700 bg-slate-900 p-3 text-base sm:p-2 sm:text-sm">
          {[0, 25, 50, 100, 250].map(value =>
            <option value={value} key={value}>{value === 0 ? "Solo segmento seleccionado" : `${value} m`}</option>
          )}
        </select>
      </label>
      <p className="text-[11px] text-slate-400">Lat {location.latitude.toFixed(6)} · Lon {location.longitude.toFixed(6)} · {segmentIds.length} tramo(s) vinculado(s)</p>
      {error && <p role="alert" className="text-xs text-red-400">{error}</p>}
      <p className="text-[11px] text-slate-400">Demo colaborativa: máximo 3 reportes por navegador cada 15 minutos. Los reportes serán visibles para todos.</p>
      <div className="flex gap-2">
        <button type="button" onClick={onCancel} className="min-h-11 flex-1 rounded border border-slate-700 px-3 py-2 text-sm sm:min-h-0 sm:text-xs">Cancelar</button>
        <button type="submit" disabled={saving} className="min-h-11 flex-1 rounded bg-cyan-700 px-3 py-2 text-sm font-semibold hover:bg-cyan-600 disabled:opacity-50 sm:min-h-0 sm:text-xs">
          {saving ? "Registrando..." : "Crear incidente"}
        </button>
      </div>
    </form>
  );
}
