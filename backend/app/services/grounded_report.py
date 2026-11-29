"""Constrained focus selection; render only established scenario facts."""
import json
import logging
import os
from urllib.request import Request, urlopen

from app.services import generator
from app.services.decision_specialization import LEVELS
from app.services.road_model_facts import road_facts

log = logging.getLogger("nexus.grounded_report")
RENDERING = "grounded_templates_v1"
REASONS = {
    "no_route_after": "Se pierde conectividad en la simulación.",
    "preexisting_no_route": "La falta de ruta ya existía en el baseline; no es una pérdida nueva.",
    "hypothetical_recovery_verify_access": "La conectividad se recupera en la hipótesis, no implica reapertura física.",
    "high_weighted_cost_increase": "El costo ponderado aumenta en grado alto; revisar el desvío.",
    "medium_weighted_cost_increase": "El costo ponderado aumenta en grado medio; revisar el desvío.",
    "structural_vulnerability": "Existe vulnerabilidad topológica; revisar conectividad.",
    "temporal_review": "Revisar la vigencia temporal del reporte; no representa una actualización real.",
    "observation_conflict_review": "Revisar las discrepancias espaciales o temporales de las observaciones.",
    "resolution_not_physical_reopening": "La resolución del registro no acredita reapertura física.",
    "major_road_review": "La clasificación cartográfica indica una vía principal; revisar el escenario.",
    "mapped_single_lane_review": "El mapa registra un carril; no acredita capacidad actual.",
    "unverified_mentions_review": "Las menciones textuales no acreditan cierres ni condiciones de campo.",
    "reported_severity": "Conservar la gravedad reportada, sin confundirla con el impacto calculado.",
}
SEVERITY = {"low":"baja","medium":"media","high":"alta","critical":"crítica","unknown":"desconocida"}
STATUS = {"active":"activo","resolved":"resuelto","unknown":"desconocido"}
CATEGORY = {"accident":"accidente","flood":"inundación","roadwork":"obras","protest":"protesta","fire":"incendio","weather":"clima","other":"otro","unknown":"desconocido"}
ACTION = {"monitor":"monitorear y verificar","review_detour":"revisar desvío","review_access":"revisar acceso"}

def generate_focus(facts, endpoint):
    choices = list(facts["focus_options"])
    payload = {
        "model": generator.MODEL, "stream": False, "think": False,
        "system": "Selecciona el motivo más relevante para destacar en una revisión vial hipotética. Devuelve exclusivamente un JSON con focus igual a una de las claves de focus_options. No redactes texto ni cambies acciones o prioridades. Los motivos restantes también se mostrarán.",
        "prompt": json.dumps(facts, ensure_ascii=False),
        "format": {"type":"object","properties":{"focus":{"type":"string","enum":choices}},
                   "required":["focus"],"additionalProperties":False},
        "options": {"temperature":0.0,"num_ctx":4096,"num_thread":4,"num_predict":64},
        "keep_alive":"30m",
    }
    req = Request(endpoint, data=json.dumps(payload).encode(), headers={"Content-Type":"application/json"}, method="POST")
    with urlopen(req, timeout=30) as response:
        raw = response.read(262145)
    if len(raw)>262144:
        raise ValueError("Oversized provider response")
    data = json.loads(raw)
    if data.get("model") != generator.MODEL or data.get("done") is not True or data.get("done_reason") == "length":
        raise ValueError("Unexpected provider response")
    return json.loads(data["response"])

def render(analysis, decisions, context, focus=None):
    recs = decisions["recommendations"]
    reasons = {reason for rec in recs for reason in rec["policy_reasons"]}
    ordered = [key for key in REASONS if key in reasons]
    if not ordered:
        ordered = ["reported_severity"]
    if focus in ordered:
        ordered = [focus] + [key for key in ordered if key != focus]
    rows = analysis["results"]
    lost = sum(r["lost_connection"] for r in rows)
    no_route = sum(r["after"] is None for r in rows)
    recovered = sum(r.get("recovered_connection",False) for r in rows)
    max_priority = max((r["review_priority"] for r in recs),key=LEVELS.get,default="low")
    actions = ", ".join(ACTION[a] for a in sorted({r["action"] for r in recs}))
    overview = (f"Escenario simulado: {len(rows)} sentidos evaluados; {lost} pérdidas nuevas de conectividad, "
                f"{no_route} sin ruta posterior y {recovered} recuperaciones hipotéticas. "
                f"Reporte de {CATEGORY.get(context['category'],'desconocido')}; estado {STATUS.get(context['event_status'],'desconocido')}; "
                f"gravedad reportada {SEVERITY.get(context['reported_severity'],'desconocida')}. "
                f"Prioridad de revisión {SEVERITY[max_priority]}. "
                f"Observaciones válidas no verificadas: {context['valid_observation_count']}. "
                f"Medidas: {actions or 'sin medidas'}.")
    body = " ".join(REASONS[key] for key in ordered)
    return overview + " " + body + " No mide flujo, velocidad ni tiempo de viaje; no acredita condiciones reales."

def report(analysis, decisions, context, *, use_model=False, runner=None):
    recs = decisions["recommendations"]
    relevant = {reason for rec in recs for reason in rec["policy_reasons"]}
    options = {k:v for k,v in REASONS.items() if k in relevant}
    if not options:
        options = {"reported_severity":REASONS["reported_severity"]}
    default = next(iter(options))
    computed = render(analysis, decisions, context, default)
    output = {"summary":computed,"computed_summary":computed,"source":"rules","model":None,
              "requires_review":True,"rendering":RENDERING,"focus":default,"focus_source":"rules",
              "execution":{"status":"not_requested","inference_verified":False}}
    if not use_model:
        return output
    endpoint = os.getenv("NEXUS_GENERATOR_URL")
    if not endpoint:
        return {**output,"execution":{"status":"not_configured","inference_verified":False}}
    if not generator.SLOT.acquire(blocking=False):
        return {**output,"execution":{"status":"fallback","reason":"busy","inference_verified":False}}
    try:
        facts = {"focus_options":options,"event_context":context,
                 "actions":sorted({r["action"] for r in recs}),
                 "review_priorities":sorted({r["review_priority"] for r in recs}),
                 "road_details":[road_facts(r) for r in sorted(analysis["results"],key=lambda r:(not r["lost_connection"],{"high":0,"medium":1,"unknown":2,"low":3}.get(r["impact"],4)))[:3]],
                 "direction_count":len(analysis["results"])}
        try:
            choice = (runner or generate_focus)(facts,endpoint)
        except Exception as exc:
            log.warning("Focus provider failed (%s); using rules",type(exc).__name__)
            return {**output,"execution":{"status":"fallback","reason":"provider_error","inference_verified":False}}
        if not isinstance(choice,dict) or set(choice)!={"focus"} or not isinstance(choice["focus"],str) or choice["focus"] not in options:
            log.warning("Focus response rejected by schema; using rules")
            return {**output,"execution":{"status":"fallback","reason":"invalid_focus","inference_verified":False}}
        return {**output,"summary":render(analysis,decisions,context,choice["focus"]),
                "source":"qwen","model":generator.MODEL,"focus":choice["focus"],"focus_source":"qwen",
                "execution":{"status":"success","inference_verified":True}}
    finally:
        generator.SLOT.release()
