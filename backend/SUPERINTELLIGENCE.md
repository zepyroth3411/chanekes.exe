# NEXUS — SuperInteligence: contrato v0.1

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
| POST | `/superintelligence/recommend` | Igual a simulate | Análisis y recomendaciones por reglas |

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

Objeto con `analysis` (misma respuesta anterior), `mode: "rules"`, `model: null`, `recommendations` (lista de objetos con `segment_id`, `origin_node`, `target_node`, `action`, `note`). Acciones: review_access, review_detour, monitor. Aún no se cargan Laya ni Qwen.

### Errores

404: segmento desconocido. 422: cuerpo inválido, factor fuera de rango o IDs repetidos. 503: grafo o estados no disponibles. Un resultado sin ruta es HTTP 200 con ruta null, no un error HTTP.

### Integración del mapa

Seleccionar tramo, enviar analyze o simulate, resaltar `results[].after.segment_ids`, mostrar pérdida de conexión si after es null. Usar recommend para mostrar recomendaciones. No aplicar el cambio persistente hasta que el operador lo confirme; para ello usar el PATCH existente `/roads/{segment_id}/status`. Los IDs provienen de las propiedades de los segmentos originales.

### Límites

Se calcula una ruta de costo mínimo por par dirigido; no se calcula flujo vehicular, tiempo real, capacidad, demanda ni impacto global. No hay predicción de tráfico ni restricciones de giro adicionales al grafo. La primera solicitud carga la red; limitar solicitudes concurrentes y tamaño de escenarios en la demo. Los modelos quedan para el siguiente incremento. El nombre del archivo de entrada existente y palabras reservadas de Python deben revisarse con las reglas exactas del evento.
