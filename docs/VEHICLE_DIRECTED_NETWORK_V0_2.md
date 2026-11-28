# NEXUS — Directed Vehicle Network v0.2

**Estado:** PR independiente, sin fusionar ni desplegar.

## Qué cambia

La primera versión de los carritos conectaba tramos mediante coordenadas GeoJSON, sin certeza sobre los sentidos legales. Ahora el Core entrega **aristas dirigidas** derivadas de `road_graph.json`, con `u` y `v` explícitos, y geometría orientada del segmento; el frontend enlaza un tramo solo cuando `v` coincide con el `u` siguiente.

`GET /roads/vehicle-network?west=&south=&east=&north=`

Respuesta resumida:
```json
{
  "network_id": "chihuahua_master",
  "scope": "directed_viewport_only",
  "is_simulated": true,
  "edge_count": 1,
  "max_edges": 1800,
  "edges": [{
    "segment_id": "osm_example",
    "u": "111",
    "v": "222",
    "length_m": 105.4,
    "coordinates": [[-106.075,28.633],[-106.074,28.633]],
    "geometry_approximate": false
  }],
  "limitations": "La zona recorta conectividad; no incluye giros prohibidos ni velocidades reales."
}
```

Los nodos/valores son ilustrativos. Coordenadas son pares [longitud, latitud]. La geometría se orienta usando los extremos del grafo. Cuando la geometría de la carretera no coincide suficientemente, se devuelve el segmento recto entre nodos del grafo con `geometry_approximate=true`, en vez de afirmar una forma real.

## Límites deliberados

- Bounding box validado con el límite actual del Core (máximo 0.025° por dimensión).
- Máximo 1800 aristas; una zona más densa devuelve 422, nunca una lista truncada y aparentemente completa.
- Solo se incluyen aristas cuyos **dos extremos** estén dentro de la zona. El borde del sector puede producir rutas incompletas.
- No se envía todo el grafo al navegador; el archivo maestro se carga y cachea en el backend.
- El endpoint no lee ni escribe eventos, `road_status.json`, observaciones ni evaluaciones.
- La simulación frontend se mantiene local y apagada hasta que se pulse iniciar.
- Son recorridos conectados cortos, **todavía no rutas óptimas desde origen hasta destino**.
- La red OSM no contiene todas las restricciones de giros/semáforos. No equivalen a conducción legal completa.
- La geometría/coste mostrado es ficticio y no contiene velocidad ni congestión observada.

## Próxima etapa

Añadir vehículos con origen y destino seleccionados del subgrafo y buscar una ruta dirigida válida (Dijkstra/A*) con un plan de desvío que use los **mismos IDs de segmentos** que `POST /events/{event_id}/evaluate`. Hasta entonces no afirmar redirección o reducción de retrasos.

## Pruebas

`python -m pytest -q backend/tests/test_vehicle_network.py` desde la raíz, con dependencias instaladas (o `cd backend && python -m pytest -q tests/test_vehicle_network.py`).

Los tests comprueban orientación contraria al GeoJSON, recorte de conectividad por zona, rechazo de bounding boxes inválidos y rechazo explícito de zonas densas. Frontend: TypeScript, ESLint y build.

**Prueba manual requerida:** abrir NEXUS, activar vehículos, girar/zoom/cambiar de zona, comprobar que los carritos siguen las calles y no se interrumpen los reportes existentes. Medir duración de la primera carga de grafo antes de publicar a alto tráfico.
