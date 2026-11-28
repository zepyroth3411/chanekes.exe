# NEXUS Event Impact Adapter — Contrato v1

**Estado:** implementado en la rama `feature/event-impact-adapter` (PR encadenada sobre PR #14); no ejecuta el modelo, no persiste un análisis ni modifica calles.

## Objetivo

Preparar la entrada que el equipo Intelligence necesita **sin adelantarnos a su motor**. El Core consulta un `event_id`, reúne los segmentos asociados manualmente y los intersectados geométricamente por el radio, verifica que los IDs existan en el grafo maestro dirigido, e informa al operador cuáles puede seleccionar.

El resultado **no es un cierre ni una predicción de tráfico**.

## API actual del adaptador

`GET /events/{event_id}/scenario-candidates?limit=100&offset=0`

- `limit`: 1–200; por defecto 100.
- `offset`: desde 0; paginación estable sobre IDs ordenados.
- 404 si no existe el evento; 422 si la paginación es inválida; 503 si no está disponible la red vial.
- Solo consulta: no modifica `events.json`, `observations.json`, `road_status.json` ni la red.
- Los segmentos asociados manualmente que no figuren en el grafo se devuelven en `invalid_manual_segment_ids`, no como candidatos válidos.
- Cuando el incidente no tiene candidatos, `status=no_segments`; cuando tiene más de diez, `status=selection_required`. **Nunca se eligen los primeros diez para enviarlos al modelo.**
- `selected_changes` siempre es `[]`, hasta que exista una selección explícita del operador.

Ejemplo simplificado de respuesta:

```json
{
  "contract_version": "1.0",
  "event_id": "00000000-0000-4000-8000-000000000002",
  "data_mode": "simulation",
  "status": "ready_for_selection",
  "spatial_radius_m": 50,
  "candidates_total": 2,
  "candidates_offset": 0,
  "candidates_limit": 100,
  "candidates": [
    {"segment_id": "osm_example_a", "association": "manual"},
    {"segment_id": "osm_example_b", "association": "spatial"}
  ],
  "has_more": false,
  "invalid_manual_segment_ids": [],
  "max_model_segments": 10,
  "selected_changes": [],
  "scenario_templates": [
    {
      "effect": "unchanged",
      "model_status": "normal",
      "title": "Sin restricción hipotética",
      "assumption": "No se aplica ningún cambio vial sobre el segmento seleccionado."
    },
    {
      "effect": "reduced_capacity",
      "model_status": "congested",
      "title": "Capacidad reducida hipotética",
      "assumption": "Solo en el motor experimental, el costo de distancia recibe un factor; no se conoce la capacidad ni la velocidad real."
    },
    {
      "effect": "closed",
      "model_status": "blocked",
      "title": "Cierre total hipotético",
      "assumption": "Se elimina temporalmente el paso por el segmento elegido dentro del cálculo, no del mapa ni de la red guardada."
    }
  ],
  "assumptions": ["..."],
  "limitations": ["..."]
}
```

Los IDs del ejemplo son ilustrativos. `data_mode=simulation` caracteriza el escenario preparado, **no verifica si la fuente original del incidente fue real**.

## Para el equipo Intelligence

El siguiente contrato, todavía **no implementado**, sería:

1. Consultar `GET /events/{event_id}`.
2. Consultar `GET /events/{event_id}/observations` (PR #14).
3. Consultar `GET /events/{event_id}/scenario-candidates` (esta PR).
4. El operador selecciona de **uno a diez segmentos** y un efecto hipotético para cada uno.
5. Traducir `effect` a los valores admitidos por su motor, conservando el supuesto.
6. Ejecutar el motor sobre una copia lógica, con baseline explícito.
7. Devolver rutas y costos, procedencia de cálculos, límites y recomendaciones; nunca aplicar directamente un `PATCH` de estados.

El motor experimental usa `normal | congested | blocked`. En este adaptador son **etiquetas de aproximación para escenarios hipotéticos**, no estados observados. La reducción de capacidad no tiene todavía una calibración real y solo multiplica el costo ponderado por distancia.

## Casos que cubren las pruebas

- Unión de segmentos manuales y espaciales; atribución `manual | spatial | both`.
- Validación contra los IDs del grafo; reporte de IDs manuales inválidos.
- Cero segmentos y radio cero: no inventar geometrías ni resultados.
- Más de diez segmentos: selección requerida, paginación y lista de cambios vacía.
- Evento inexistente y parámetros incorrectos: HTTP 404/422.
- No modificar el archivo original de eventos.

## Por qué no hay integración del modelo aún

El equipo Intelligence todavía está adaptando su rama a `main`. No debemos asumir que sus modelos están operativos, que calculan tiempos de viaje, ni que la intersección espacial significa cierre de circulación. Esta PR entrega los **candidatos y los tres tipos de hipótesis** para que su motor los pueda consumir en cuanto se acuerde la firma.

**Nota operativa:** el `GET` usa la red vial cacheada y el índice espacial, cuyo primer acceso puede consumir CPU y memoria; introducir cuotas/caché y medidas de latencia antes de exponer a grandes audiencias o ejecutar muchas evaluaciones concurrentes.

## Ajustes de contrato

El endpoint es interno, requiere token de operador y permanece bloqueado en el proxy publico. unchanged significa retain_baseline; restore_access es una restauracion hipotetica expresa. event_source conserva el origen del incidente y data_mode describe el escenario simulado. invalid_spatial_segment_ids informa discrepancias entre dataset e indice. El indice de IDs se construye bajo exclusion mutua.
