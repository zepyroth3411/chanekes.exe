"""Produce bounded message drafts, not deliveries."""
import json
import os
from urllib.request import Request, urlopen
from app.services.generator import MODEL, SLOT
from app.services.notification_policy import policy

LABELS = {"accident": "accidente", "flood": "inundacion", "roadwork": "obras",
          "protest": "protesta", "fire": "incendio", "weather": "clima",
          "other": "incidente"}


def generate(facts, endpoint):
    payload = {"model": MODEL, "stream": False, "think": False,
               "system": "Redacta una alerta vial breve en espanol. Solo usa los datos dados. No afirmes cierres, rutas, ubicaciones ni hechos verificados. Las menciones textuales pueden estar negadas o ser incorrectas; no son hechos. No incluyas instrucciones de emergencia. Devuelve texto plano.",
               "prompt": json.dumps(facts, ensure_ascii=False),
               "options": {"temperature": .1, "num_ctx": 2048, "num_predict": 100}}
    request = Request(endpoint, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=30) as response:
        data = json.loads(response.read(262144))
    if data.get("model") != MODEL or data.get("done") is not True:
        raise ValueError("Unexpected response")
    return data["response"]


def draft(context, kind="incident_alert", runner=generate):
    if kind not in ("incident_alert", "receipt", "resolved", "recent_digest"):
        raise ValueError("Invalid notification kind")
    if kind == "resolved" and context["status"] != "resolved":
        raise ValueError("Event is not resolved")
    if kind == "incident_alert" and context["status"] != "active":
        raise ValueError("Event is not active")
    prefix = "SIMULACION: " if context["source"] == "simulation" else "Reporte sin verificar: "
    category = LABELS[context["category"]]
    count = context["affected_segment_count"]
    texts = {"receipt": "Tu reporte fue registrado.",
             "resolved": "El registro fue marcado como resuelto.",
             "incident_alert": f"Se registro un reporte de {category}. Segmentos en el area: {count}. Consulta el mapa.",
             "recent_digest": f"Reporte de {category} y {len(context['related_event_ids'])} reportes posiblemente relacionados. Consulta el mapa."}
    result = {"title": "NEXUS - aviso vial", "body": prefix + texts[kind],
              "source": "rules", "kind": kind, **policy(context)}
    endpoint = os.getenv("NEXUS_GENERATOR_URL")
    if kind in ("receipt", "resolved") or not endpoint or not SLOT.acquire(blocking=False):
        return result
    try:
        facts = {"category": category, "reported_severity": context["reported_severity"],
                 "source": context["source"], "kind": kind, "affected_segment_count": count,
                 "related_reports": len(context["related_event_ids"]),
                 "scope": context["scope"],
                 "structural_bridge_count": context["structural_bridge_count"],
                 "review_priority": result["review_priority"],
                 "lifecycle": {k: context.get("lifecycle", {}).get(k) for k in ("freshness", "age_minutes", "minutes_since_update", "timeline_valid")},
                 "text_signals": context.get("text_signals", {}),
                 "road_types": context.get("road_types", {})}
        body = runner(facts, endpoint).strip()
        if not body or len(body) > 240 or any(c in body for c in "<>") or any(ord(c) < 32 for c in body):
            return result
        return {**result, "body": prefix + body, "source": "qwen"}
    except Exception:
        return result
    finally:
        SLOT.release()


def scenario_draft(analysis, decisions, context):
    """Use the same evaluated facts and accepted recommendations; no second provider call."""
    from app.services.decision_specialization import LEVELS
    recs = decisions["recommendations"]
    priority = max((r["review_priority"] for r in recs), key=LEVELS.get, default="low")
    lost = sum(r["lost_connection"] for r in analysis["results"])
    recovered = sum(r.get("recovered_connection", False) for r in analysis["results"])
    category = LABELS.get(context["category"], "incidente")
    body = (f"SIMULACION: {category}. {lost} conexiones perdidas y {recovered} recuperadas "
            "en el escenario calculado. Revisar recomendaciones; no confirma condiciones reales.")
    return {"title":"NEXUS - aviso vial","body":body,"source":"rules",
            "review_priority":priority,"actions":sorted({r["action"] for r in recs}),
            "requires_review":True,"delivery_allowed":False,"kind":"scenario_review"}
