# NEXUS Intelligence — Guía de integración técnica

> **Actualización de coordinación (28-nov-2026):** este documento describe una etapa anterior de integración. Para el contrato conjunto propuesto entre App/Core e Intelligence, consultar [NEXUS_SHARED_INTEGRATION_CONTRACT_V1.md](./NEXUS_SHARED_INTEGRATION_CONTRACT_V1.md). El sitio público ya permite reportes simulados limitados mediante `POST /events/public`, además de presencia y sincronización de incidentes. El contrato nuevo sigue en revisión; no constituye una API implementada.


Documento de traspaso para el equipo de razonamiento y recomendaciones.
**Estado: contrato actual y planes diferenciados, no funcionalidades ya implementadas.**

## 1. Objetivo

NEXUS representa una red vial real de Chihuahua para analizar incidentes
urbanos y apoyar decisiones con datos geoespaciales. El Core mantiene
la fuente de verdad; el módulo Intelligence deberá **consultar herramientas**
y devolver explicaciones con evidencia y límites explícitos.

No presentar una simulación o un radio geométrico como tráfico medido.

## 2. Arquitectura disponible

- Frontend: Next.js 16, React 19, TypeScript, MapLibre; servicio Railway
  `nexus-interface` (público).
- Core: FastAPI / Python 3.12; servicio Railway `nexus-core` (privado).
- Datos viales: `backend/data/networks/chihuahua_master/roads.geojson` y
  `road_graph.json`. El grafo es dirigido y contiene conexiones viales.
- Persistencia de incidentes: `events.json` en volumen Railway montado
  en `/data` (`NEXUS_DATA_DIR`). No se utiliza una base transaccional.
- Estados viales históricos: `road_status.json`, actualmente separados de
  los incidentes. Los valores `congested` y `blocked` son estados
  manuales heredados, **no estimaciones automáticas**.
- Sincronización visual: cada navegador consulta `GET /api/events`
  cada 15 segundos; comparación de snapshots; sin recarga de mapa.
  Al volver a la pestaña se solicita una actualización.
- Seguridad pública: por defecto las escrituras POST/PATCH están bloqueadas
  en el frontend; se permite únicamente el POST de cálculo de impacto,
  que es una operación sin mutación. El backend no tiene dominio público.

## 3. API de Core implementada

| Método | Ruta | Propósito |
|---|---|---|
| GET | `/health` | Salud del servicio |
| GET | `/roads/viewport?west=&south=&east=&north=` | Segmentos del área visible |
| GET | `/roads/graph` | Grafo vial maestro (respuesta grande; evitar descarga repetida) |
| GET | `/events` | Lista de incidentes; filtro `?status=active` |
| GET | `/events/{event_id}` | Obtener un incidente |
| POST | `/events` | Crear incidente (escritura protegida en el acceso público) |
| PATCH | `/events/{event_id}/resolve` | Resolver un incidente |
| POST | `/events/{event_id}/impact` | Calcular intersecciones espaciales, sin mutación |

Desde el frontend público se utiliza el prefijo `/api/`;
la conexión interna se realiza mediante el proxy de Next.js.

### Ejemplo de evento

```json
{
  "title": "Accidente vial de prueba",
  "description": "Escenario de demostración",
  "category": "accident",
  "severity": "high",
  "source": "simulation",
  "location": {
    "latitude": 28.633,
    "longitude": -106.075,
    "segment_ids": []
  },
  "impact_radius_m": 50
}
```

Categorías: `accident`, `flood`, `roadwork`, `protest`,
`fire`, `weather`, `other`.

Severidades: `low`, `medium`, `high`, `critical`.

Estados: `active`, `resolved`. Orígenes: `manual`,
`simulation`, `external`.

El cálculo de impacto devuelve:
```json
{
  "event_id": "UUID",
  "impact_radius_m": 50,
  "manual_segment_ids": [],
  "affected_segment_ids": [],
  "affected_count": 0
}
```

Los IDs y cifras del ejemplo son ilustrativos: consultar el endpoint
para obtener resultados reales. La intersección geométrica **no prueba**
congestión, cierre real ni tiempo de retraso.

## 4. Capacidades que sí existen

- Explorar la red vial real de Chihuahua en un círculo desplazable.
- Fijar una zona geográfica sin perderla al cambiar el zoom.
- Crear, consultar y resolver incidentes; mantener historial persistente.
- Calcular segmentos que cruzan el radio de influencia.
- Dibujar radios, pins y categorías con colores superpuestos.
- Contar incidentes, tramos afectados y fusiones visibles.
- Refrescar incidentes entre navegadores con consistencia eventual (~15 s).

## 5. Capacidades que NO existen todavía

- Tráfico en tiempo real, velocidades medidas o fuentes validadas.
- Motor de vehículos y asignación de rutas simuladas.
- Recalcular tiempos de viaje o rutas ante afectaciones.
- Agente de razonamiento que ejecute herramientas.
- Sesiones de simulación aisladas por visitante.
- Autenticación y permisos de operadores.
- Sincronización instantánea entre clientes.

## 6. Contrato recomendado para el módulo Intelligence

Diseñar una capa independiente que consuma servicios del Core mediante
herramientas explícitas, por ejemplo:

1. `list_active_events` — consultar el registro de incidentes.
2. `get_event_impact` — consultar segmentos afectados por evento.
3. `get_road_segments` — consultar segmentos por una zona limitada.
4. `get_network_summary` — obtener métricas compactas (endpoint futuro).
5. `simulate_scenario` — ejecutar simulaciones con entradas controladas
   (endpoint futuro, no disponible hoy).

Las respuestas deberán distinguir **dato observado**, **evento registrado**,
**resultado geométrico**, **resultado de simulación** e **inferencia**.
No inventar métricas de congestión, tiempo o rutas si el Core no las calcula.

No consumir `GET /roads/graph` completo en cada consulta de usuario.
El módulo necesitará endpoints resumidos o caché del grafo para
hacer cálculos de rutas.

## 7. Consideraciones de coordinación

- Un único Core con archivo JSON y una instancia Railway. No soporta
  transacciones distribuidas ni varias réplicas de escritura.
- Los visitantes actuales comparten incidentes globales, pero no las
  ubicaciones de sus mapas.
- Los cambios son visibles dentro del siguiente intervalo de sondeo,
  sujeto a conectividad y visibilidad de pestaña.
- Para el futuro: API de simulaciones, `simulation_id`, autenticación
  y persistencia transaccional antes de abrir escrituras a todos.
- Versionar esquemas y documentar cada endpoint nuevo antes de integrarlo.

## 8. Referencias

- `backend/app/schemas/events.py` — esquemas y enums.
- `backend/app/routes/events.py` — rutas de eventos.
- `backend/app/services/spatial_impact.py` — intersecciones espaciales.
- `backend/app/routes/roads.py` — rutas de la red vial.
- `frontend/src/lib/api.ts` — contratos del frontend.
- `frontend/src/features/map/EventPins.ts` — sincronización visual.
- `docs/RAILWAY_DEPLOYMENT.md` — infraestructura y seguridad.
