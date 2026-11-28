# NEXUS

### Urban Intelligence Engine

**Transforming urban complexity into actionable intelligence.**

---

## Sobre NEXUS

NEXUS es una plataforma de inteligencia urbana diseñada para explorar, analizar y simular escenarios sobre infraestructura vial real, facilitando la toma de decisiones en entornos urbanos.

El proyecto combina procesamiento geoespacial, visualización interactiva, teoría de grafos y Super Intelligence para construir una plataforma extensible orientada a resolver problemas del mundo real.

Su escenario inicial de operación es la ciudad de Chihuahua, México.

## Problemática

Las ciudades enfrentan desafíos constantes relacionados con la movilidad, congestionamientos, incidentes viales y capacidad de respuesta ante situaciones críticas.

La falta de herramientas que integren información geográfica, condiciones viales y análisis de escenarios dificulta comprender el impacto de las decisiones sobre la infraestructura urbana.

NEXUS busca reducir esta brecha mediante una representación digital de la ciudad que permita transformar información compleja en conocimiento accionable.

## Objetivos

- Representar infraestructura vial utilizando datos geográficos reales.
- Explorar y analizar redes urbanas de manera interactiva.
- Evaluar el impacto de bloqueos y congestionamientos.
- Simular escenarios urbanos.
- Optimizar rutas y estrategias de movilidad.
- Generar recomendaciones mediante Super Intelligence.
- Facilitar la toma de decisiones basada en datos.

## Arquitectura

NEXUS utiliza una arquitectura modular que separa la presentación, el procesamiento geoespacial y los futuros servicios de razonamiento.

| Componente | Responsabilidad |
|---|---|
| NEXUS Interface | Visualización e interacción con el usuario. |
| NEXUS Core | Procesamiento geoespacial y gestión de redes viales. |
| NEXUS Data | Datos geográficos, grafos y estados viales. |
| NEXUS Intelligence | Interpretación, razonamiento y recomendaciones. |

## Stack tecnológico

### Frontend

- Next.js
- React
- TypeScript
- Tailwind CSS
- MapLibre GL JS
- pnpm

### Backend

- Python
- FastAPI
- Uvicorn
- OSMnx
- NetworkX
- Shapely
- HTTPX
- Pydantic

### Datos geoespaciales

- OpenStreetMap
- GeoJSON
- Grafos dirigidos
- Índices espaciales
- Redes viales urbanas

## Super Intelligence Integration

Esta sección está reservada para documentar el modelo que será integrado al ecosistema NEXUS.

El objetivo de esta integración es incorporar capacidades de interpretación contextual, razonamiento sobre escenarios urbanos y generación de recomendaciones fundamentadas en los datos de la plataforma.

### Configuración del modelo

| Característica | Especificación |
|---|---|
| Proveedor | Pendiente |
| Modelo | Pendiente |
| Versión | Pendiente |
| Modalidades | Pendiente |
| Método de integración | Pendiente |
| Contexto geoespacial | Pendiente |
| Herramientas disponibles | Pendiente |
| Estado | Por integrar |

### Capacidades previstas

- Interpretación de consultas en lenguaje natural.
- Análisis contextual de condiciones urbanas.
- Consulta de información geoespacial.
- Evaluación de escenarios.
- Generación de recomendaciones.
- Explicación de resultados.
- Apoyo a la toma de decisiones.

La selección del modelo y sus capacidades definitivas se documentarán conforme avance el desarrollo.

## Estructura del proyecto

```text
chanekes.exe/
├── backend/
│   ├── app/
│   ├── data/
│   ├── requirements.txt
│   └── README.md
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   └── README.md
├── .venv/
├── .gitignore
└── README.md
```

El entorno virtual se genera localmente y se excluye del control de versiones.

## Requisitos

- Python 3.12 recomendado.
- Node.js.
- pnpm.
- Git.
- PowerShell.

## Instalación

Clonar el repositorio:

```powershell
git clone https://github.com/zepyroth3411/chanekes.exe.git
cd chanekes.exe
```

La configuración de cada componente se encuentra en su documentación correspondiente.

| Componente | Documentación |
|---|---|
| Backend | [Guía de configuración](./backend/README.md) |
| Frontend | [Guía de configuración](./frontend/README.md) |

## Despliegue en Railway

La configuración de contenedores, persistencia y CI/CD se documenta en [docs/RAILWAY_DEPLOYMENT.md](./docs/RAILWAY_DEPLOYMENT.md).

## Servicios locales

| Servicio | Dirección |
|---|---|
| NEXUS Interface | http://localhost:3000 |
| NEXUS Core | http://localhost:8000 |
| Documentación de servicios | http://localhost:8000/docs |

## Roadmap

### Base tecnológica

- [x] Arquitectura modular.
- [x] Red vial de Chihuahua.
- [x] Visualización geográfica interactiva.
- [x] Consulta de segmentos viales.
- [x] Delimitación de zonas urbanas.
- [x] Gestión de estados viales.

### Desarrollo y expansión

- [ ] Integración de componentes visuales.
- [ ] Motor de optimización de rutas.
- [ ] Simulación de escenarios urbanos.
- [ ] Comparación de escenarios.
- [ ] Dashboard de indicadores.
- [ ] Integración del modelo de Super Intelligence.
- [ ] Generación contextual de recomendaciones.
- [ ] Despliegue de la plataforma.

## Datos geográficos

NEXUS utiliza información geográfica proveniente de OpenStreetMap.

© OpenStreetMap contributors.

https://www.openstreetmap.org/copyright

## Equipo

**Los Chanekes**

Proyecto presentado en Super Intelligence Hackathon Chihuahua 2026.

**Reto:** SI for the Real World.

## Origen y evolución

NEXUS incorpora una base tecnológica preexistente de procesamiento geoespacial y visualización urbana, sobre la cual Los Chanekes desarrollan nuevas capacidades durante el hackatón.

---

**NEXUS — Understanding cities. Empowering decisions.**
