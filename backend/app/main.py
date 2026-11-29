from fastapi import FastAPI, Depends
from app.services.operator_access import require_operator
from app.services.model_status import model_status, probe_models
from fastapi.middleware.cors import CORSMiddleware
from app.services.operator_body_limit import OperatorBodyLimit

from app.routes.roads import router as roads_router
from app.routes.events import router as events_router
from app.routes.presence import router as presence_router
from app.routes.observations import router as observations_router
from app.routes.impact_adapter import router as impact_adapter_router
from app.routes.event_evaluation import router as event_evaluation_router

from app.routes.scenario_publication import router as scenario_publication_router

app = FastAPI(
    title="NEXUS Core",
    description="Urban Intelligence Engine",
    version="0.5.7",
)

app.add_middleware(OperatorBodyLimit)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(roads_router)
app.include_router(events_router)
app.include_router(presence_router)
app.include_router(observations_router)
app.include_router(impact_adapter_router)
app.include_router(event_evaluation_router)
app.include_router(scenario_publication_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "nexus-core"}


@app.get("/superintelligence/models", dependencies=[Depends(require_operator)])
def models():
    return model_status()


@app.post("/superintelligence/models/probe", dependencies=[Depends(require_operator)])
def probe():
    return probe_models()
