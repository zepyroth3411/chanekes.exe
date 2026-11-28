# NEXUS Core

Urban Intelligence Engine | Los Chanekes

## Descripción

Servicio de procesamiento geoespacial de NEXUS, encargado de gestionar la red vial, consultar segmentos geográficos, administrar estados viales y generar sectores para simulaciones urbanas.

## Requisitos

- Python 3.12 recomendado.
- pip.
- Git.
- PowerShell.

## Configuración del entorno

Ejecutar los siguientes comandos desde la raíz del repositorio.

### 1. Crear el entorno virtual

```powershell
python -m venv .venv
```

### 2. Activar el entorno virtual

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 3. Actualizar pip

```powershell
python -m pip install --upgrade pip
```

### 4. Instalar dependencias

```powershell
python -m pip install -r backend/requirements.txt
```

### 5. Acceder al backend

```powershell
cd backend
```

### 6. Validar el código

```powershell
python -m compileall -q app
```

### 7. Iniciar el servidor

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

## Servicios locales

- Servidor: http://localhost:8000
- Documentación interactiva: http://localhost:8000/docs
- Estado del servicio: http://localhost:8000/health

## Dependencias principales

- FastAPI: servicios web.
- Uvicorn: servidor de aplicaciones.
- HTTPX: comunicación HTTP.
- Pydantic Settings: configuración.
- OSMnx: procesamiento de redes geográficas.

## Red vial

La red maestra contiene segmentos y conexiones correspondientes a la ciudad de Chihuahua, obtenidos de OpenStreetMap.

Los archivos procesados se encuentran en `data/networks/chihuahua_master/`.

Los archivos fuente se encuentran en `data/source/`.

Los estados de los segmentos se almacenan en `data/road_status.json`.

## Endpoints

| Método | Ruta | Descripción |
|---|---|---|
| GET | /health | Estado del servicio |
| GET | /roads | Zona inicial |
| GET | /roads/viewport | Consulta de calles visibles |
| GET | /roads/graph | Grafo vial completo |
| POST | /roads/load | Metadatos de la red |
| POST | /roads/sectors | Generación de sectores |
| PATCH | /roads/[segment_id]/status | Actualización de segmentos |

## Consideraciones

El entorno virtual se genera en la raíz del repositorio y no se incluye en el control de versiones.

Los archivos geográficos deben conservar su estructura original.

Se recomienda respaldar los estados viales antes de reemplazar los datos locales.

## Datos geográficos

© OpenStreetMap contributors.

https://www.openstreetmap.org/copyright

## Equipo

Los Chanekes — Super Intelligence Hackathon Chihuahua 2026.

Este servicio incorpora la base tecnológica existente de NEXUS.
## Registro de eventos urbanos (recuperación v0.5.7)

Los eventos se almacenan localmente en `backend/data/events.json`, creado automáticamente con el primer evento. El archivo está ignorado por Git; no es una fuente de datos geográficos y no debe reemplazar la red maestra.

Cada evento contiene categoría, severidad, fuente, ubicación, `segment_ids` asociados manualmente y `impact_radius_m` (de 0 a 1000 metros). Los registros anteriores sin radio se interpretan con radio cero.

| Método | Ruta | Descripción |
|---|---|---|
| POST | /events | Registrar incidente |
| GET | /events | Listar; admite `?status=active` o `resolved` |
| GET | /events/{event_id} | Consultar por UUID |
| PATCH | /events/{event_id}/resolve | Marcar resuelto sin borrar historial |
| POST | /events/{event_id}/impact | Calcular segmentos impactados sin guardar cambios |

El análisis de radio usa EPSG:32613 (metros), geometrías de `data/networks/chihuahua_master/roads.geojson` e índice Shapely STRtree. `affected_segment_ids` combina los segmentos vinculados manualmente con los que intersectan el radio. **Una intersección geométrica representa influencia simulada, no cierre confirmado de la vía.** El frontend de eventos se incorpora en una fase posterior.

### Verificación

Con el entorno activado y estando dentro de `backend`:

```powershell
python -m compileall -q app
python -m unittest discover -s tests -v
python -m uvicorn app.main:app --reload --port 8000
```

Abrir `http://127.0.0.1:8000/docs` para probar `POST /events` y `POST /events/{event_id}/impact`. Las pruebas automatizadas usan un archivo temporal de eventos y no sobrescriben tus registros locales.
