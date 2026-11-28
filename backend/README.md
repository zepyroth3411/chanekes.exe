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