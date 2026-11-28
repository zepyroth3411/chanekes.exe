# NEXUS — Observaciones simuladas de eventos (contrato implementado v1)

**Rama de trabajo:** `feature/simulated-event-observations` (pendiente de merge).
**Fuente de verdad:** eventos y despliegue de `main`.

Este incremento permite adjuntar varias observaciones de prueba a **un mismo evento ya registrado**, conservando la API de eventos, la sincronización de 15 s y la persistencia original de incidentes. No se integran cámaras, sensores ni noticias reales todavía.

## 1. Conceptos clave

- `event_id`: identidad de un incidente, que **no cambia** con la llegada de evidencias.
- `observation_id`: identidad única de una observación asociada al incidente.
- `source_type`: `camera | sensor | citizen | news`.
- `data_mode`: siempre `simulation` en esta primera versión. No confundir el canal (cámara) con el carácter simulado de sus datos.
- `verification_status`: siempre `unverified` al crear. No se aceptan declaraciones de corroboración enviadas por el cliente.
- `observed_at`: fecha/hora de la señal simulada; requiere zona horaria. `received_at` lo asigna el servidor.
- `location`: coordenadas opcionales. Una noticia simulada sin ubicación sigue siendo válida; el Core no inventa coordenadas.

**Un evento puede tener 0, 1 o muchas observaciones.** Este incremento no intenta detectar automáticamente duplicados, ni deduce que dos observaciones sean suficientes para confirmar un accidente.

## 2. Endpoints del Core

| Método | Ruta | Comportamiento |
|---|---|---|
| `GET` | `/events/{event_id}/observations` | Devuelve observaciones ordenadas por `observed_at`; 404 si no existe el evento; lista vacía para eventos antiguos |
| `POST` | `/events/{event_id}/observations` | Adjunta una **observación simulada**; 201 con el registro o 404/422 |

**Importante:** la ruta `POST` es para integración interna/pruebas. El proxy público Next.js mantiene bloqueadas las escrituras que no estén explícitamente autorizadas; **no modificar** `NEXUS_DEMO_WRITES=false` para habilitarla. En un incremento posterior habrá una vía autenticada, con cuotas y permisos, para ingesta de productores.

El `GET` puede utilizarse como consulta desde el Core o el proxy actual, sin cambiar las pantallas hasta que se agregue el panel de fuentes.

### Ejemplo: adjuntar una cámara simulada

```http
POST /events/00000000-0000-4000-8000-000000000002/observations
Content-Type: application/json
```

```json
{
  "source_type": "camera",
  "source_reference": "demo-cam-014",
  "observed_at": "2026-11-28T16:20:00-06:00",
  "summary": "La cámara de demostración detectó un posible choque.",
  "location": {"latitude": 28.633, "longitude": -106.075},
  "evidence_ref": "frame-demo-014"
}
```

### Ejemplo: respuesta

```json
{
  "source_type": "camera",
  "source_reference": "demo-cam-014",
  "observed_at": "2026-11-28T22:20:00Z",
  "summary": "La cámara de demostración detectó un posible choque.",
  "location": {"latitude": 28.633, "longitude": -106.075},
  "evidence_ref": "frame-demo-014",
  "observation_id": "00000000-0000-4000-8000-000000000001",
  "event_id": "00000000-0000-4000-8000-000000000002",
  "data_mode": "simulation",
  "verification_status": "unverified",
  "received_at": "2026-11-28T22:20:04Z"
}
```

IDs y timestamps de salida ilustrativos. Nunca debe fabricarse una observación real a partir de estos ejemplos.

### Otros canales simulados

- `sensor`: referencia de sensor; describir en `summary` la lectura simulada. Para lecturas tipadas y unidades, ampliar el contrato por versión, no insertar valores arbitrarios.
- `citizen`: referencia del reporte; no asumir identidad verificada.
- `news`: referencia de noticia ficticia; ubicación opcional. No se consulta ni se descarga un artículo real en esta etapa.

## 3. Persistencia y compatibilidad

- Archivo independiente `NEXUS_DATA_DIR/observations.json` en el volumen Railway `/data`.
- Escrituras atómicas de archivo y bloqueo por proceso; **una sola réplica**. No ofrece transacciones cruzadas con `events.json`.
- Eventos antiguos: `GET .../observations` devuelve `[]`; ningún atributo de `UrbanEvent` se modifica.
- No se almacena material multimedia. `evidence_ref` es solo una referencia opaca.
- Antes de migrar a varios productores simultáneos o varias réplicas, cambiar a almacenamiento transaccional y permisos de ingesta.

## 4. Lo que debe consumir el equipo Intelligence

El flujo recomendado es:

1. `GET /events/{event_id}` para consultar el acontecimiento.
2. `GET /events/{event_id}/observations` para obtener procedencia/evidencia simulada.
3. `POST /events/{event_id}/impact` para obtener **candidatos geométricos** a evaluación.
4. El futuro Event Impact Adapter prepara hipótesis por segmento y las manda al motor de rutas, **sin mutar estados**.

El motor de decisiones **no** debe convertir automáticamente cada segmento dentro del radio en `blocked`, ni tratar `verification_status=unverified` como un hecho confirmado.

## 5. Pruebas

```bash
cd backend
python -m unittest discover -s tests -v
```

`test_observations.py` comprueba: cuatro fuentes sobre el mismo evento, compatibilidad con datos antiguos, persistencia, 404 sin evento, 422 por fuente desconocida, zona horaria obligatoria y rechazo de verificación autodeclarada.

**Siguiente tarea App/Core:** añadir un panel visual de observaciones y adaptador de impacto a hipótesis. **Siguiente tarea Intelligence:** consumir este contrato por `event_id` y conservar intacto el Core actual.

## Controles internos actualizados

Ambos endpoints requieren Authorization: Bearer con el secreto NEXUS_OPERATOR_TOKEN del Core. Sin configuracion quedan deshabilitados (503); credencial incorrecta: 401. El proxy publico los bloquea siempre. GET admite limit 1–200 y offset >=0. POST limita el cuerpo a 64 KiB y rechaza fechas futuras. Reintentos con el mismo contenido retornan la observacion existente; no se garantiza idempotencia de solicitudes distintas. No guardar ni exponer el secreto en el frontend.
