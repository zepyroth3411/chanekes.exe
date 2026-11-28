# NEXUS — Contrato compartido de integración v1.0 (propuesta para revisión)

**Estado:** propuesta de coordinación; **no es un contrato implementado ni una aprobación de merge**.  
**Rama base:** `main` (aplicación y Core desplegados).  
**Trabajo experimental a adaptar:** `feature/superintelligence`.  
**Objetivo:** desarrollar en paralelo la interfaz/ingesta de eventos y el motor de evaluación vial, con un punto de integración estable y sin afectar producción.

> **Regla:** `main` es la fuente de verdad de los contratos HTTP, entidades y despliegue vigentes. Incorporaremos los componentes útiles de la rama experimental de forma aditiva, mediante PR(s) pequeñas y pruebas. No reemplazar `backend/app/main.py`, dependencias, rutas ni despliegue de `main` con copias antiguas.

## 1. Situación comprobada (28-nov-2026)

### Implementado en `main`

- FastAPI, con routers `/roads`, `/events` y `/presence`.
- `UrbanEvent` persistido en JSON en volumen de Railway: `id`, `title`, `reporter_name`, `description`, `category`, `severity`, `source`, `location`, `impact_radius_m`, `status` y timestamps.
- `source` **actual** = `manual | simulation | external`; describe el modo de origen del registro. **No** distingue cámara/sensor/persona/noticia.
- `POST /events/public` admite reportes públicos **simulados**, con apodo y límites; otros cambios públicos permanecen restringidos por el proxy.
- `GET /events`, `GET /events/{id}`, `PATCH /events/{id}/resolve`, `POST /events/{id}/impact`. Este último **solo calcula** IDs de segmentos que intersectan el radio; no prueba un cierre ni modifica la red.
- Frontend Next.js/MapLibre: mapa circular, pins, hover, detalles, autores, presencia y sincronización por sondeo cada 15 s. Despliegue Railway frontend público y Core privado.
- Dataset vial maestro `roads.geojson` y grafo dirigido `road_graph.json`.

### Existe **solo en la rama experimental**

- `/superintelligence/analyze`, `/simulate`, `/recommend`, `/health`, `/models`.
- `RoadEngine` con Dijkstra dirigido, `RoadContext` con métricas topológicas, recomendaciones por reglas y adaptadores opcionales de decisión y redacción.
- Entrada actual: hasta diez `{segment_id,status}`, `status=normal|congested|blocked`, y `congestion_factor`.
- Resultado: diferencias de rutas y **costo ponderado de distancia**, no tiempo ni flujo vehicular; no persiste cambios.
- Los modelos externos no tienen inferencia verificada. El propio documento experimental declara que no hay predicción de tráfico real.

### Diferencia de ramas que hay que atender

En la comparación revisada, `feature/superintelligence` estaba **35 commits adelante y 9 detrás de `main`**. Su `backend/app/main.py` no incluye los routers de eventos y presencia. **No fusionar la rama íntegra sin reconciliarla**: adaptar o seleccionar cambios sobre una rama nueva basada en `main`. Conservar endpoints, CI, Docker y persistencia actuales.

## 2. Vocabulario y dominios

| Concepto | Definición | Ejemplo |
|---|---|---|
| **Evento / incidente** | Acontecimiento urbano único en el mapa | Accidente a las 16:20 |
| **Observación** | Dato recibido desde una fuente; puede ser falso, duplicado o incompleto | Persona reporta un choque |
| **Fuente** | Canal/dispositivo que originó una observación | `citizen`, `camera`, `sensor`, `news` |
| **Modo de dato** | Distingue demostración y mundo real | `simulation` o `observed` (propuesto) |
| **Evidencia** | Referencia trazable a la observación original y metadatos | ID de cámara, lectura, URL |
| **Verificación** | Estado de corroboración, separado de confianza numérica | `unverified`, `corroborated`, `rejected` |
| **Impacto espacial** | Segmentos que intersectan un radio o asociación explícita | 8 segmentos intersectados |
| **Hipótesis vial** | Cambio **propuesto** en un escenario, no una medición | Bloquear **un** segmento |
| **Evaluación** | Comparación reproducible entre escenarios sobre el grafo | Ruta antes/después |
| **Recomendación** | Orientación sujeta a revisión y evidencia | Revisar desvío |

**Un evento puede tener múltiples observaciones.** Cámara, sensor, persona y noticia **no son cuatro tipos de incidente**. El evento es `accident`, `flood`, etc.; esas cuatro etiquetas identifican el tipo de fuente de cada observación.

**No suponer corroboración por coincidencia aproximada.** En la primera iteración las observaciones se adjuntarán manualmente a un evento conocido o se conservarán separadas; la asociación/deduplicación automática queda pendiente de reglas verificables.

## 3. Objetivo de extremo a extremo

```text
Cámara | Sensor | Persona | Noticia (reales o simuladas)
                         |
                  Observation Ingest
                         |
            Registro del evento + evidencias
                         |
           GET /events/{id} + POST /events/{id}/impact
                         |
              Event Impact Adapter (sin mutar)
                         |
          Propuestas de escenarios por segmento
                         |
      RoadEngine: before / after + contexto topológico
                         |
          Reglas + servicios opcionales del modelo
                         |
          Decisiones explicadas + límites + auditoría
                         |
        Frontend NEXUS: panel de análisis del evento
```

**Principio de seguridad:** todo análisis será de lectura/hipotético. No cerrar calles, resolver incidentes ni modificar `road_status.json` como consecuencia automática de una recomendación.

## 4. Contrato de observación/evidencia propuesto (NO implementado)

Inicialmente **aditivo** respecto de `UrbanEvent`, para no romper `GET /events`, el polling ni los incidentes históricos. Proponer entidad separada `EventObservation` en la capa de ingesta (no forzarla aún a `EventCreate`).

```json
{
  "observation_id": "00000000-0000-4000-8000-000000000001",
  "event_id": "00000000-0000-4000-8000-000000000002",
  "source_type": "camera",
  "source_reference": "camera-014",
  "data_mode": "simulation",
  "observed_at": "2026-11-28T16:20:00-06:00",
  "received_at": "2026-11-28T16:20:04-06:00",
  "location": {"latitude": 28.633, "longitude": -106.075},
  "summary": "Posible choque sobre la vía",
  "verification_status": "unverified",
  "confidence": null,
  "evidence_ref": null
}
```

**Campos/validaciones a pactar:**

- `observation_id`: UUID único. `event_id`: UUID opcional hasta vincular observación con evento; no confundir ambas identidades.
- `source_type`: `camera | sensor | citizen | news`. Futuras fuentes requieren versión del esquema; `external` puede quedarse como compatibilidad en `UrbanEvent.source`.
- `data_mode`: `simulation | observed`, **independiente** del tipo de fuente. Una cámara de demostración es `camera + simulation`.
- `source_reference`: identificador acotado del dispositivo, reporte o artículo; no dar por hecho que está autenticado.
- `observed_at` y `received_at`: timestamps con zona horaria y en orden lógico; usar UTC de almacenamiento y mostrar horario local.
- `location`: opcional para noticias no geolocalizadas; nunca inventar coordenadas. Datos sin ubicación no generan impacto vial hasta ser localizados.
- `verification_status`: `unverified | corroborated | rejected`; flujo de decisión y quién lo cambia a definir.
- `confidence`: opcional, 0–1 **solo si la fuente define qué significa y cómo fue calibrado**. No promediar puntuaciones heterogéneas.
- `evidence_ref`: referencia opaca o URL permitida por política. No almacenar automáticamente videos, fotografías, datos personales o texto completo de noticias.
- Limitar tamaños, validar URL/identificadores y aplicar control de permisos a las futuras rutas de ingesta.

**Compatibilidad:** los eventos existentes sin observaciones siguen siendo válidos. `reporter_name` permanece como atribución de UI autodeclarada, no identidad verificada.

## 5. Contrato de evaluación por evento propuesto (NO implementado)

Proponemos un endpoint **interno del Core**, usando el evento ya registrado y su impacto:

`POST /events/{event_id}/evaluate`

Solicitud canónica (cuerpo plano, contrato v1.0):

```json
{
  "contract_version": "1.0",
  "scenario_id": "demo-closure-01",
  "changes": [{"segment_id": "osm_example", "effect": "closed"}],
  "baseline": {},
  "historical": false,
  "congestion_factor": 2.0
}
```

- `changes`: **hipótesis expresas**, generadas por operador o por una regla documentada; nunca inferir que TODOS los segmentos intersectados están bloqueados.
- `effect`: `closed | reduced_capacity | unchanged | restore_access` (propuesta). Adaptador inicial: `closed -> blocked`, `reduced_capacity -> congested` **solo como aproximación ponderada**, `unchanged -> retain_baseline`; registrar claramente la conversión. Esto **no** significa que la vía esté realmente congestionada.
- El `RoadEngine` experimental admite hasta 10 segmentos distintos. Definir límites, política de selección, errores y paginación/agregación antes de admitir radios que produzcan muchos segmentos. **No elegir arbitrariamente los primeros 10**.
- El evento y la evaluación se relacionan por `event_id`; no alterar `UrbanEvent.status` ni estados viales al analizar.
- Para casos sin localización/segmentos, devolver respuesta estructurada `insufficient_data`; no fabricar rutas.
- El baseline debe declarar qué estados se incluyeron. Preferir escenario base explícito en la integración, en lugar de heredar silenciosamente `road_status.json` de desarrollo.

Respuesta sugerida (campos clave):

```json
{
  "contract_version": "1.0",
  "event_id": "00000000-0000-4000-8000-000000000002",
  "scenario_id": "demo-closure-01",
  "status": "completed",
  "simulation": true,
  "spatial_impact": {"affected_segment_ids": ["osm_example"], "affected_count": 1},
  "assumptions": ["Se supuso cierre total del segmento osm_example"],
  "metrics": {
    "metric_type": "weighted_distance_cost",
    "lost_connections": 0,
    "evaluated_directions": 1
  },
  "recommendations": [
    {"action": "review_detour", "reason": "Escenario hipotético", "requires_review": true}
  ],
  "model_execution": {"decision_source": "rules", "generator_source": "rules"},
  "limitations": ["No mide tráfico ni tiempo de viaje"]
}
```

**No inventar** métricas de minutos, congestión real, vehículos afectados o impacto económico. `cost_change_pct` es porcentaje de **distancia ponderada**, no de tiempo. Si `after=null`, mostrar «Sin ruta disponible en el grafo para este par dirigido», no «La ciudad quedó incomunicada».

**Códigos de contrato sugeridos:** 404 evento inexistente; 422 solicitud/segmento inválido; 409 evento sin candidatos o contexto temporal que requiere revisión; 429 saturación/cuota; 503 red o motor no disponible. Definir tiempo máximo, tamaño de resultados y cancelación en implementación.

## 6. Trabajo dividido entre equipos

### Equipo App/Core (nosotros)

1. **C1 — Contrato y pruebas:** revisar/consensuar este documento, mantener `main` como referencia y agregar fixtures JSON versionados.
2. **C2 — Modelo de observaciones:** schemas y persistencia aditiva de `EventObservation`; consulta por evento; compatibilidad con incidentes antiguos. Empezar con observaciones simuladas `citizen`, `sensor`, `camera`, `news`, sin conectar fuentes externas todavía.
3. **C3 — Event Impact Adapter:** dado `event_id`, obtener evento y segmentos espaciales, validar pertenencia al grafo, devolver contexto y **escenarios sugeridos no ejecutados**, con supuestos.
4. **C4 — UI de análisis:** panel desde ficha del incidente con «Analizar escenario», estado de carga, errores, supuestos, métricas tipadas y rutas alternativas; no editar calles automáticamente.
5. **C5 — Operación y seguridad:** rutas internas protegidas por proxy, timeout/límites, caché y métricas, y desplegar solo después de pruebas.

### Equipo Intelligence (compañero)

1. **M1 — Actualización de base:** crear rama nueva **desde `main` actual** e incorporar selectivamente `RoadEngine`, `RoadContext`, `decision`, `generator`; conservar routers actuales, `backend/Dockerfile`, `NEXUS_DATA_DIR` y `backend/requirements.txt`.
2. **M2 — Motor puro:** exponer función interna tipada `evaluate(changes, baseline, factor)`, sin depender de estado global mutable; reglas como fallback y salida reproducible.
3. **M3 — Entrada por evento:** consumir el contrato C3 y devolver salidas de evaluación por `event_id`, sin asumir que un radio equivale a cierres.
4. **M4 — Modelos opcionales:** reportar `not_configured | configured_unverified | verified` según prueba real; usar reglas si falla un proveedor; separar datos calculados de narración.
5. **M5 — Rendimiento/pruebas:** medir carga del grafo de ~49 mil nodos y ~75 mil segmentos que documenta su rama; controlar concurrencia y tamaño de escenarios; añadir pruebas a CI, sin despliegue experimental directo a producción.

**Frontera estable:** nosotros entregamos **eventos + evidencias + escenarios**; el equipo Intelligence devuelve **evaluación + recomendaciones + procedencia del cálculo**. Ambos conservan IDs y versiones.

## 7. Secuencia de PR e hitos de aceptación

| Orden | PR / trabajo | Responsable | Para aprobar |
|---|---|---|---|
| 0 | Acordar este contrato | Ambos | Sin discrepancias abiertas en nombres, campos y límites |
| 1 | Fixtures de evento, observación, escenario y respuesta | App/Core | Contratos versionados y validables |
| 2 | Motor puro + tests adaptado sobre main | Intelligence | No rompe /events, /presence, /health ni red vial |
| 3 | Observaciones simuladas + API de consulta | App/Core | 4 tipos de fuente; 1 evento puede tener varias observaciones |
| 4 | Adaptador impacto -> escenario, sin escrituras | App/Core | 0 segmentos y >10 segmentos manejados explícitamente |
| 5 | Endpoint integrado de evaluación por evento | Ambos | Caso de cierre, desvío, no ruta y fallback por reglas |
| 6 | Panel UI de análisis | App/Core | Renderiza explicaciones y métricas, conserva mapa y sincronización |
| 7 | Validación en Railway experimental | Ambos | Recursos, privacidad, cuotas, healthchecks, latencia y rollback |
| 8 | Merge y despliegue | Ambos | CI verde + revisión funcional + aprobación explícita |

### Pruebas de aceptación conjuntas mínimas

- Persona reporta accidente simulado: conserva `reporter_name`, aparece en otro navegador en el próximo polling.
- Una cámara y una noticia simuladas se asocian al **mismo** evento; no se crean duplicados solo por recibir evidencias.
- Sensor sin coordenadas: observación válida, pero **sin inventar** impacto espacial.
- Radio de incidente con varios segmentos: el resultado espacial no equivale a bloqueo total.
- Cierre hipotético: motor muestra antes/después, distancia ponderada y ruta alternativa o `null`.
- Servicio de modelo no disponible: respuesta por reglas con origen explícito.
- Actualización de incidentes existentes y atributos faltantes: sin errores de lectura.
- Visitante público no puede resolver ni cambiar estados viales. El nuevo análisis deberá ser de solo lectura y con límites de recursos.
- Varias personas consultando el mismo evento no sobrescriben resultados ni modifican el registro.

## 8. Riesgos y decisiones pendientes para la revisión conjunta

1. **Política de verificación y duplicados:** ¿adjuntar observaciones manualmente primero? Recomendado para v1.
2. **Persistencia:** JSON + instancia única sirve para demo. Si agregamos múltiples productores, evaluaciones y auditoría concurrente, planificar PostgreSQL; no asumir transacciones en JSON.
3. **Hipótesis vial:** quién decide `closed` vs `reduced_capacity`; no deducir cierres solo de severidad. Recomendación inicial: confirmación explícita de operador.
4. **Casos grandes:** límite de 10 segmentos en motor experimental y radios de hasta 1000 m en Core; diseñar estrategia controlada antes de unirlos.
5. **Métricas:** distancia ponderada **no** es tiempo. No agregar nombres como `delay_minutes` antes de tener modelo de velocidades.
6. **Performance:** precarga/caché del grafo, memoria del análisis topológico, límites de simultaneidad y protección de los endpoints costosos.
7. **Autorización:** no habilitar todas las escrituras ni publicar servicios del modelo en Internet. El proxy público solo debe exponer análisis acotado.
8. **Sincronización:** el sondeo existente cada 15 s refleja eventos; **no** implica sincronización automática de evaluaciones ni observaciones hasta que se implemente.
9. **Terminología de producto:** usar «NEXUS Intelligence», «motor de decisiones», «análisis» y «simulación» en interfaces y documentos.
10. **Costos de cómputo:** validar Ollama/servicios de decisión en entornos separados con límites antes de considerar despliegue permanente.

## 9. Referencias técnicas

**Main:** `backend/app/schemas/events.py`, `backend/app/routes/events.py`,
`backend/app/services/spatial_impact.py`, `backend/app/routes/presence.py`,
`frontend/src/lib/api.ts`, `frontend/src/features/map/EventPins.ts`,
`docs/INTELLIGENCE_HANDOFF.md`, `docs/RAILWAY_DEPLOYMENT.md`.

**Rama experimental:** `backend/app/routes/superintelligence.py`,
`backend/app/services/superintelligence.py`, `topology.py`, `decision.py`,
`generator.py`, `model_status.py`, `backend/SUPERINTELLIGENCE.md`.

**Proceso de revisión:** comentar esta PR o proponer cambios mediante commits separados. La aprobación del documento no implica aprobación automática del código experimental.

## 10. Reconciliación de las PR encadenadas

Revisión de desarrollo: #14, #15 y #16. La ruta canónica es POST /events/{event_id}/evaluate, con cuerpo plano: contract_version opcional (1.0), scenario_id, changes, baseline, congestion_factor. El baseline es explícito, global, máximo 100 estados; los cambios se limitan a candidatos del evento, máximo 10. unchanged conserva baseline; restore_access establece normal solo como hipótesis expresa; reduced_capacity sobre blocked se rechaza. Restaurar acceso no acredita reapertura ni permite modificar el estado persistido. El contexto temporal y las observaciones se resumen por separado; ninguna observación no verificada altera automáticamente el escenario. Las referencias privadas no se envían al modelo. Los nuevos endpoints permanecen internos; se bloquean desde el proxy público. La evaluación conserva reglas por defecto. El límite experimental es una evaluación concurrente por proceso. Controles incorporados posteriormente: token privado NEXUS_OPERATOR_TOKEN, límite de cuerpo de 64 KiB, respuesta tipada, revisión SHA-256 del dataset, HTTP 409 para datos insuficientes o revisión temporal, presupuesto cooperativo de 5 s para rutas y límite de respuesta de 1 MiB. Quedan pendientes mediciones completas de carga, cuotas por identidad de operador, verificación de proveedores e integración de notificaciones. No se autoriza despliegue ni merge a producción con esta actualización.

La autorización por token compartido se limita al entorno interno experimental; sin token configurado las operaciones nuevas devuelven 503. Mantener el secreto fuera del cliente público. El modo historical utiliza el registro disponible, no reconstruye estados históricos. No habilitar el análisis en producción hasta completar pruebas y aprobación operativa. El cálculo de rutas no incluye en su presupuesto la carga fría ni la lectura de archivos. Las nuevas PR conservan las rutas previas y no incorporan proveedores externos.
