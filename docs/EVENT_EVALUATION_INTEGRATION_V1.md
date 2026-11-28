# NEXUS — Evaluación integrada por incidente v1 (experimental)

**Estado:** implementado en la PR encadenada sobre `feature/event-impact-adapter` (#15), que a su vez depende de #14. **No está desplegado.**

## Qué reutilizamos de feature/superintelligence

Incorporamos selectivamente `RoadEngine` (Dijkstra dirigido, comparación antes/después, `evaluate(changes, baseline, factor)`), `RoadContext` y sus pruebas unitarias. **No se incorporan** todavía servicios externos de generación/decisión, infraestructura Ollama/Ollaya ni envío de notificaciones. Se mantiene la fuente actual de incidentes, observaciones y mapa de `main`.

## Nuevo endpoint del Core

`POST /events/{event_id}/evaluate`

Operación **read-only en sus efectos**, aunque utiliza POST para recibir un escenario. El frontend público no tiene acceso a esta escritura; se requiere un flujo de operador autenticado y límites de recursos antes de habilitarla a visitantes.

```json
{
  "scenario_id": "choque-independencia-cierre-a",
  "changes": [
    {"segment_id": "osm_example", "effect": "closed"}
  ],
  "baseline": {},
  "congestion_factor": 2.0
}
```

**Reglas:**

- Obligatorio seleccionar manualmente **1–10 segmentos distintos** del conjunto derivado del incidente `GET /events/{id}/scenario-candidates`. No seleccionar automáticamente todos los segmentos intersectados.
- Efectos: `closed` -> `blocked`; `reduced_capacity` -> `congested` como heurística por distancia; `unchanged` **conserva el estado explícito del baseline** (por defecto `normal`).
- `baseline` explícito opcional, solo con IDs válidos dentro del ámbito del incidente; `{}` significa todas las calles normales, **no** cargar estados manuales heredados.
- Factor 1–10. Cálculo sin escrituras y sin llamadas a modelos.
- 404 para evento desconocido, 422 para parámetros duplicados, fuera del ámbito o inválidos, 503 cuando no se puede cargar/calcular la red.
- El resultado incluye `contract_version`, `event_id`, `scenario_id`, cambios seleccionados, `analysis`, `recommendations`, `decision_source=rules`, `persisted=false`, `metric_type=weighted_distance_cost`, supuestos y limitaciones.
- **No representa tráfico en tiempo real**, rutas optimizadas para usuarios reales ni cambios efectivos de calles.
- Para medir confiabilidad y latencia, usar grafo real en entorno aislado; las pruebas automáticas de integración emplean un grafo diminuto determinístico.

## Ejemplo de consulta desde otro servicio interno

1. `GET /events/{id}`: obtener incidente.
2. `GET /events/{id}/observations`: ver procedencia de cámara/sensor/persona/noticia simulada (#14).
3. `GET /events/{id}/scenario-candidates`: examinar asociaciones espaciales y manuales (#15).
4. Elegir un conjunto de hasta diez segmentos y su efecto, más un baseline explícito.
5. `POST /events/{id}/evaluate` y mostrar resultado; conservar la fuente `rules` y advertencias.

## Pendientes antes de producción

- Limitar concurrencia/CPU, medir memoria de grafo y topología, fijar cuotas por operador, timeouts/cancelaciones, incluir versión del grafo en la salida, truncamiento y límites de respuesta, y autenticación.
- Revisión de reglas de selección y de interpretación de `unchanged`.
- Validar despliegue experimental y comparación de resultados con el equipo Intelligence.
- Unificar versiones con el contrato compartido de PR #13.
- Modelos de decisión, generación de explicaciones y notificaciones se integran en PR(s) separadas, solo tras validar inferencia y controles de recursos.

## Guardas de integración

Los endpoints nuevos quedan deshabilitados sin NEXUS_OPERATOR_TOKEN y bloqueados por el proxy público. El análisis es hipotético, incluso cuando historical=true: esto permite analizar el registro actual de un incidente obsoleto o resuelto, no reconstruye un snapshot histórico. Las fechas inconsistentes se rechazan. Ausencia de candidatos o contexto que requiere revisión: 409. Saturación: 429. El motor admite una evaluación por proceso, un presupuesto cooperativo de 5 s para búsqueda de rutas y un límite de respuesta de 1 MiB (si se excede, 503 sin resultado parcial). El presupuesto no incluye lectura de archivos, inicialización del grafo o serialización. El baseline global admite hasta 100 estados y restore_access expresa una hipótesis sobre el estado agregado, no acredita que otras restricciones hayan desaparecido. Los proveedores externos permanecen deshabilitados y no se realizan escrituras. La huella de red se calcula una vez por proceso; reiniciar el servicio si cambia el dataset. El despliegue debe mantener el Core privado y no configurar el token hasta validar carga y autorización.
