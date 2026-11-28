# NEXUS — Vehicle Simulation v0.1

**Estado:** prototipo frontend, sin simulador de tráfico de ingeniería ni integración aún con Intelligence.

## Alcance implementado

- Motor completamente local en el navegador: `frontend/src/features/map/VehicleSimulation.ts`.
- Usa exclusivamente las geometrías de calles recibidas mediante el endpoint **existente** `GET /roads/viewport`, no descarga `/roads/graph` completo ni introduce nuevos endpoints.
- Cada vehículo aparece sobre un tramo de la red cargada. Construye recorridos cortos enlazando el extremo final de un tramo con el inicial de otro, en el sentido de las coordenadas disponibles. Cuando finaliza el recorrido, se genera otro; no representa un vehículo real.
- Renderiza iconos de autos en una capa MapLibre independiente. Solo muestra autos dentro del círculo geográfico de NEXUS.
- Panel responsive para iniciar/pausar, cambiar cantidad (5–50), velocidad visual ×1/×2/×5 y reiniciar. Apagado inicialmente; cada visitante controla únicamente su simulación local.
- No cambia los incidentes, el conteo de visitantes, la red persistida ni las PR #13–#16.

## Limitaciones explícitas

**El GeoJSON de visualización no codifica por sí solo todas las restricciones de dirección del grafo.** La dirección de las coordenadas se toma como dirección de movimiento para este prototipo, pero no debe presentarse como ruteo vehicular validado ni como cumplimiento de sentidos viales. Antes de la fase con orígenes/destinos necesitamos consultar la conectividad **dirigida real** del grafo del Core mediante una API acotada.

- No usa todavía el algoritmo de rutas del equipo Intelligence ni calcula origen/destino, ETA o velocidades reales.
- No hay semáforos, giros reglamentarios, interacción entre vehículos, filas, capacidad vial, congestión emergente ni redirección al registrar un incidente.
- Los recorridos se reconstruyen al cambiar de zona/viewport. El método y las distancias son ilustrativos.
- Los iconos se limitan al círculo; autos fuera de la zona pueden existir en la simulación local pero permanecen ocultos.
- El motor usa `requestAnimationFrame` y limita la actualización de GeoJSON a alrededor de 20 FPS; en móviles con baja potencia reducir el número de autos.
- Los vehículos no se sincronizan entre visitantes ni requieren persistencia.

## Siguiente fase

1. API de rutas cortas y dirigidas del Core, con límites de área/tamaño para evitar descargar el grafo completo.
2. Origen/destino, ruta explícita por `segment_id` y reproducción reproducible por `simulation_id`/semilla.
3. Evaluar cierre hipotético desde `POST /events/{id}/evaluate`, recalcular solo recorridos afectados y mostrar el antes/después sin escribir estados viales.
4. Métricas derivadas de simulación y revisión de rendimiento en iPhone, sin presentarlas como tráfico observado.

## Validación manual

- Abre el mapa en escritorio/iPhone y pulsa `Vehículos`; empieza con 30.
- Comprueba Iniciar, Pausar, ×2, ×5 y Reiniciar.
- Cambia de ubicación y zoom; no deben congelarse ni desaparecer los pins de incidentes.
- Comprueba que la cuenta de usuarios y los incidentes se siguen sincronizando.
- Comprueba que no aparecen peticiones nuevas a endpoints privados.
