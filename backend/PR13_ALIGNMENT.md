# NEXUS — Alineación experimental con PR #13

Referencia: https://github.com/zepyroth3411/chanekes.exe/pull/13 (propuesta en revisión, versión 1.0, revisión 53b327766c15286bfc25251ab93bd52045e56f9d). No constituye aprobación de integración.

## Estado y frontera

- M1: la rama experimental ya incorpora la base ea195b25 mediante 0767f775. Se mantienen los routers de eventos, presencia, red vial y salud, Docker y configuración de datos. Para futuras PR de integración selectiva, partir de la rama principal vigente; no fusionar toda la rama experimental.
- M2: RoadEngine.evaluate(changes, baseline, factor) recibe mapas de estados por ID, con 1–10 cambios distintos, factor finito 1–10 y estados normal/congested/blocked. Un baseline vacío significa toda vía normal. No lee archivos ni modelos; no escribe estados. Devuelve baseline_states, metric_type=weighted_distance_cost, resultados dirigidos y persisted=false. Orden de cambios estable. La ruta HTTP experimental previa conserva su contrato y el baseline persistido para compatibilidad; no usarla como contrato nuevo.
- M3: el adaptador de impacto y la entidad de observación son responsabilidad App/Core. El motor no transforma automáticamente exposición espacial, severidad o coincidencia en cierres ni corroboración. La futura evaluación por evento debe recibir cambios expresos, validar pertenencia y preservar IDs. No se crea todavía la ruta HTTP propuesta.
- M4: el inventario de modelos no prueba inferencia. Procedencia de recomendaciones y textos separada; reglas como respaldo. No declarar verified hasta ejecutar una prueba real.
- M5: medir inicialización, memoria y latencia de escenarios sobre el grafo local. CI usa pytest; falta validar las nuevas pruebas y presupuesto de recursos.

## Decisiones propuestas para discusión conjunta

1. Motor puro: mapas explícitos; conversión de efectos en el adaptador: closed -> blocked; reduced_capacity -> congested (costo aproximado); unchanged -> normal. Este último significado debe confirmarse si hay estados previos no normales.
2. Respuesta sin datos: preferimos status=insufficient_data estructurado; confirmar si HTTP 200 o 409. IDs desconocidos o cambios fuera del ámbito autorizado: 422 propuesto.
3. Más de diez segmentos expuestos: conservar todos en el resultado espacial; operador elige hasta diez hipótesis; nunca truncar en silencio ni cerrar todos.
4. Salida: pares dirigidos antes/después, costo de distancia ponderada, recomendaciones con revisión y procedencia, versión e identificador del escenario. No estimar minutos, demanda ni tráfico observado.
5. El contextualizador de notificaciones permanece como extensión experimental: las relaciones son posibles coincidencias, no deduplicación ni evidencia. No se envían mensajes, no se infiere identidad, no se modifica ningún evento. La fuente heredada del evento no equivale a source_type de observación.
6. Definir límite total de ejecución, concurrencia, tamaño de respuesta, control de acceso y fixtures antes de publicar el endpoint. Las observaciones y evidencias no se envían a los modelos sin una proyección acordada.

No modificar la rama principal, proxy público ni despliegue. No implementar el esquema de observaciones o la API conjunta hasta acordar sus campos y responsabilidades.
