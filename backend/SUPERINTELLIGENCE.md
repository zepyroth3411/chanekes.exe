# NEXUS — SuperInteligence: contrato v0.4

## Setup
El router ya está registrado en el backend. No se requieren dependencias nuevas respecto al ZIP original; se requiere Pydantic 2. Para pruebas: `python -m pip install pytest`.

Desde `backend/`:

```powershell
python -m pytest -q tests/test_superintelligence.py
python -m uvicorn app.main:app --port 8000
```

Base HTTP: http://localhost:8000. Swagger: /docs. Se conserva el CORS existente.

## Endpoints

| Método | Ruta | Body | Resultado |
|---|---|---|---|
| GET | `/superintelligence/health` | Ninguno | Estado del grafo y de los modelos |
| POST | `/superintelligence/analyze` | Un cambio | Resultados por dirección del tramo |
| POST | `/superintelligence/simulate` | Lista de cambios | Resultados de cambios simultáneos |
| POST | `/superintelligence/recommend` | Igual a simulate | Análisis, recomendaciones y reporte |

| GET | `/superintelligence/models` | Ninguno | Configuración e inventario de modelos |

### Health

```json
{"status":"ok","nodes":49204,"segments":74752,"decision_model":"not_configured","generator_model":"not_configured","recommendation_mode":"rules"}
```

### Analyze

```json
{"segment_id":"osm_230565134_2354951805_755310984","status":"blocked","congestion_factor":2.0}
```

### Simulate / Recommend

```json
{"changes":[{"segment_id":"osm_230565134_2354951805_755310984","status":"blocked"}],"congestion_factor":2.0}
```

`status`: normal, congested, blocked. Factor opcional (1–10, default 2); lista de 1–10 segmentos distintos. Todos los cambios se aplican juntos sobre una copia lógica de los estados guardados. Para comparar un incidente nuevo, llamar antes de guardar el nuevo estado mediante PATCH. El motor no guarda cambios.

### Respuesta de analyze y simulate

- `is_simulated`: true.
- `method`: directed_dijkstra.
- `congestion_factor`: número.
- `scope`: affected_segment_endpoints.
- `baseline`: stored_statuses.
- `persisted`: false.
- `results`: lista de resultados, uno por par dirigido de nodos de cada tramo solicitado.
- Cada resultado: `segment_id`, `origin_node`, `target_node`, `new_status`, `before`, `after`, `cost_change_pct`, `lost_connection`, `impact`.
- `before` y `after`: objeto con `node_ids` y `segment_ids` ordenados, `distance_m` y `weighted_cost`, o null si no existe ruta. El costo es distancia ponderada por congestión, no tiempo. El mapa puede resaltar segmentos por ID; no se devuelve GeoJSON.
- `cost_change_pct`: cambio porcentual de costo respecto a la ruta anterior; null si no se puede calcular. Puede ser negativo.
- `lost_connection`: true si existía ruta antes y no después.
- `impact`: high (pérdida de conexión o aumento >=50%), medium (>=15%), low (resto de cambios calculables), unknown (sin comparación). Umbrales heurísticos.

### Respuesta de recommend

Objeto con `analysis` (misma respuesta anterior), `mode: "rules"`, `model: null`, `recommendations` (lista de objetos con `segment_id`, `origin_node`, `target_node`, `action`, `note`). Acciones: review_access, review_detour, monitor. `mode` puede ser `rules` o `hybrid`; `model` es null o `laya:multilingual`. Cada recomendación puede incluir `decision_source` (`rules` o `laya`) y `model_score` (0–1, puntuación sin calibrar). El objeto `report` siempre incluye `summary`, `source` (`rules` o `qwen`), `model` (null o `qwen3:1.7b`), `requires_review` (boolean). El frontend debe mostrar el texto como contenido, no ejecutarlo ni reemplazar las métricas.

### Errores

404: segmento desconocido. 422: cuerpo inválido, factor fuera de rango o IDs repetidos. 503: grafo o estados no disponibles. Un resultado sin ruta es HTTP 200 con ruta null, no un error HTTP.

### Integración del mapa

Seleccionar tramo, enviar analyze o simulate, resaltar `results[].after.segment_ids`, mostrar pérdida de conexión si after es null. Usar recommend para mostrar recomendaciones. No aplicar el cambio persistente hasta que el operador lo confirme; para ello usar el PATCH existente `/roads/{segment_id}/status`. Los IDs provienen de las propiedades de los segmentos originales.

### Límites

Se calcula una ruta de costo mínimo por par dirigido; no se calcula flujo vehicular, tiempo real, capacidad, demanda ni impacto global. No hay predicción de tráfico ni restricciones de giro adicionales al grafo. La primera solicitud carga la red; limitar solicitudes concurrentes y tamaño de escenarios en la demo. La inferencia real de los modelos queda pendiente de validación. El nombre del archivo de entrada existente y palabras reservadas de Python deben revisarse con las reglas exactas del evento.

## Estado y configuración de modelos

GET /superintelligence/models no ejecuta inferencia y no requiere el grafo. Ejemplo sin servicios configurados:

```json
{"decision":{"model":"laya:multilingual","status":"not_configured","inference_verified":false},"generator":{"model":"qwen3:1.7b","status":"not_configured","inference_verified":false},"fallback":"rules"}
```

Decision: not_configured o configured_unverified. Generator: not_configured, unreachable, installed, not_installed. installed indica presencia en el inventario de Ollama, no prueba de inferencia. inference_verified permanece false porque esta consulta no ejecuta modelos. La disponibilidad efectiva en una solicitud se observa mediante report.source y decision_source. El inventario usa /api/tags en el mismo host del generador, con timeout de 2 s. No se devuelven direcciones internas.

Variables opcionales del servidor: NEXUS_GENERATOR_URL (http://localhost:11434/api/generate) y NEXUS_DECISION_URL (servicio compatible con el adaptador Laya, pendiente de validar). Si no se configuran, se utilizan reglas. El campo recommendation_mode de health conserva el valor rules como respaldo predeterminado; no indica el origen de una respuesta concreta.

Para el frontend, permitir hasta 45 s de espera en recommend como margen orientativo, cancelar solicitudes obsoletas y mostrar estado de carga. Los límites HTTP internos son 5 s para decisión y 30 s para generación, no un plazo total garantizado. Los demás endpoints no ejecutan modelos.

## Contexto vial ampliado

Cada resultado incluye previous_status, recovered_connection y road_context. El contexto contiene name, highway, osmid, source, segment_length_m, coordenadas de origen y destino (longitud, latitud), conteos de vecinos salientes y entrantes, reverse_connection, parallel_segment_count, weak_bridge y nodos de articulacion. Los atributos ausentes se representan con null cuando corresponda. weak_bridge describe un puente en la proyeccion no dirigida de la red estatica, descontando segmentos paralelos; no representa un puente fisico ni una medida de demanda. Las conexiones y conteos no descuentan bloqueos del escenario. La ruta dirigida sigue siendo la referencia de conectividad efectiva. El motor puede recomendar revisar un desvio cuando una conexion estructural vulnerable presenta un estado no normal. Los modelos reciben una proyeccion acotada de los atributos y distancias; el reporte incluye hasta seis sentidos prioritarios y el numero omitido. No se estiman tiempos ni flujo.

La estructura de resultados cambio de forma aditiva; generar una nueva referencia antes de comparar con modelos. La comparacion exacta de JSON antiguo contra nuevo indicara discrepancias aun si las rutas coinciden. Conservar los archivos previos como historial. El analisis topologico se construye en la carga del motor; medir su costo inicial por separado.
