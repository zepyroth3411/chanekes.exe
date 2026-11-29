# NEXUS | Railway deployment foundation

Este repositorio contiene dos servicios independientes en un monorepo.

| Servicio | Ruta raíz | Puerto interno | Exposición |
|---|---|---|---|
| `nexus-core` | `/backend` | `8000` | **Privado** |
| `nexus-interface` | `/frontend` | `3000` | **Público** |

La red vial maestra se incluye en la imagen del backend. Los datos de ejecución
(**eventos** y **estados viales**) se guardan aparte del dataset, en `/data`.

## 1. Preparar Railway

1. Crear un proyecto Railway nuevo.
2. Agregar **dos servicios vacíos** desde el mismo repositorio GitHub
   `zepyroth3411/chanekes.exe`; conectar cada servicio a `main`.
3. Configurar **Root Directory** en `/backend` para `nexus-core`
   y `/frontend` para `nexus-interface`. Los `railway.json` y
   `Dockerfile` viven dentro de esas raíces.
4. Mantener `nexus-core` **sin dominio público** y habilitar la red privada
   entre ambos servicios.
5. Agregar **un volumen persistente** al servicio `nexus-core` con
   **Mount Path: `/data`**. Sin volumen, los incidentes se perderían tras
   recrear el contenedor.
6. Para `nexus-core` definir variables:

   ```dotenv
   PORT=8000
   NEXUS_DATA_DIR=/data
   ```

7. Para `nexus-interface` definir:

   ```dotenv
   PORT=3000
   CORE_BASE_URL=http://nexus-core.railway.internal:8000
   NEXUS_DEMO_WRITES=false
   ```

   Si el nombre real del backend es distinto, reemplazar `nexus-core`
   en `CORE_BASE_URL` por el nombre de ese servicio.

8. Generar **un dominio público únicamente** para `nexus-interface`.
9. Revisar los despliegues. El healthcheck backend es `/health`;
   el frontend utiliza `/`. Verificar que la página y los endpoints
   `/api/health`, `/api/roads/viewport` y `/api/events` respondan.

## 2. Seguridad de demostración

El frontend funciona en **solo lectura por defecto en producción**:
`NEXUS_DEMO_WRITES=false` devuelve 403 para solicitudes POST/PATCH.
Esto protege la demostración pública de ediciones anónimas accidentales.
La aplicación sigue funcionando con escrituras locales en `next dev`.

Cambiar `NEXUS_DEMO_WRITES=true` **solo durante sesiones controladas**.
No equivale a autenticación: mientras esté habilitado, cualquier visitante
podrá registrar o resolver incidentes por la API de la interfaz pública.

**No asignar un dominio público al Core**, que por ahora no ofrece
autenticación propia de edición.

## 3. CI/CD

GitHub Actions valida frontend (TypeScript, ESLint, build Next.js) y backend
(compileall + unittest) al recibir pull requests y nuevos commits en `main`.
Cuando los servicios Railway están conectados a la rama `main`, Railway
despliega automáticamente sus nuevas revisiones.

**Importante**: estas acciones son validaciones, pero el repositorio todavía
no obliga mediante una regla de rama a que pasen antes de fusionar.
Configurar las reglas de protección de `main` en GitHub si se requiere
bloquear los merges de revisiones que no compilen.

## 4. Desarrollo local

El frontend utiliza por defecto `CORE_BASE_URL=http://127.0.0.1:8000`;
no hace falta configurar variables especiales para trabajar con FastAPI local.

```powershell
# Terminal backend (con dependencias instaladas)
cd backend
python -m uvicorn app.main:app --reload --port 8000

# Otra terminal
cd frontend
pnpm install
pnpm dev
```

Para probar Docker localmente, crear y arrancar ambos contenedores usando
`docker build` en cada carpeta, conectados por una red Docker que permita al
frontend alcanzar el host del backend.

## 5. Límites de esta primera etapa

- La red vial y el grafo ya están empaquetados, pero el rendimiento debe
  comprobarse en una instancia Railway real.
- El proxy no incluye todavía cuentas, cuotas ni limitación de frecuencia.
- El almacenamiento JSON con bloqueo en proceso no permite escalar a varias
  réplicas de backend. Esta primera versión supone una única instancia.
- Los estados `congested` heredados del repo no se cargan en Railway:
  el volumen nuevo inicia sin `road_status.json`; el código local anterior
  mantiene sus datos de desarrollo hasta decidir su limpieza.
- La conectividad externa del mapa base OpenFreeMap sigue siendo necesaria
  para mostrar sus mosaicos; el procesamiento vial del Core es local al
  servicio.

## 6. Optional model runtime (integration branch)

Create a third private service nexus-ollama from /ollama using the Dockerfile. One replica, start with 4 vCPU and 4 GB memory, mount a 5 GB volume at /root/.ollama. Check the image tag can be pulled before release. Keep the public domain unset. The startup script downloads qwen3:1.7b; check its ready log and /api/tags before probing.

Core variables:

    NEXUS_GENERATOR_URL=http://nexus-ollama.railway.internal:11434/api/generate
    NEXUS_ENABLE_MODELS=false

Set NEXUS_OPERATOR_TOKEN to a strong secret only on the private Core. Keep NEXUS_DECISION_URL unset for Hobby. From a private shell, use the operator Bearer token with GET /superintelligence/models and POST /superintelligence/models/probe. A successful probe verifies inference, not recommendation accuracy. Then set NEXUS_ENABLE_MODELS=true and test POST /events/{event_id}/evaluate with actual candidate IDs and use_models=true in the request. Both the server gate and the request opt-in are required. Check report.source=qwen, model_execution.generator.status=success, decision_source=rules, and no state writes. Stop Ollama or remove its URL and confirm rules fallback. Keep the public proxy unchanged; no operator token in browser. Rollback: set NEXUS_ENABLE_MODELS=false. No automatic notification delivery.

The model call may take 30 seconds in addition to graph calculation. Measure latency and memory on real Railway instances. The current Core listener may need dual-stack support depending on private network configuration. Do not deploy before CI and private smoke tests.

### Operator panel (controlled demo only)

The separate /operator route is disabled unless NEXUS_OPERATOR_PANEL=true, a distinct NEXUS_OPERATOR_PASSWORD of at least 20 characters is configured, and the server-only NEXUS_OPERATOR_TOKEN matches Core. Browser Basic authentication uses username operator and the separate password, not the Core token. Use local loopback or a private operator instance accessed over a trusted HTTPS connection; do not enable the panel on the public visitor service. Keep the public proxy unchanged. The route renders escaped server-side HTML, rejects cross-site form submissions, limits input to 16 KiB and forwards only the fixed candidates/evaluation routes. Do not put credentials in NEXT_PUBLIC variables. No polling or automatic evaluation. The panel supports pagination of candidates, explicit selection of up to ten on a page, a shared effect, an empty baseline and optional historical/model execution. Advanced mixed effects and baselines remain available via the private API. No notifications are delivered.

The Core HTTP response deadline is 40 seconds; the panel waits up to 45 seconds per upstream request. A timed-out worker may still run and retains its concurrency slot until completion. This is a response bound, not hard provider cancellation. If real load exceeds the deadline, use a separate job architecture rather than increasing concurrency blindly.

Test the panel locally with a private Core, including unauthorized access, candidate selection, successful evaluation, provider fallback, and unchanged event storage. Container CI now includes the Ollama image; this does not prove model download or runtime inference.

### Grounded report profile

Keep NEXUS_ENABLE_EXPERIMENTAL_DECISION=false and NEXUS_DECISION_URL unset. The operational report uses grounded_templates_v1: Qwen selects a permitted focus, and deterministic templates render all established facts. Verify report.focus_source=qwen and report.rendering=grounded_templates_v1 on a private evaluation. The legacy probe alone does not verify this operational path. Run python -m tools.evaluate_network --workers 2 --count 6 and the specialization suite before activation. Optional OSM enrichment is not required for this release.
