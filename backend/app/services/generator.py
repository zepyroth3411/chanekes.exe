"""Generate an advisory summary without changing computed road metrics."""
import json
import logging
import os
from threading import BoundedSemaphore
from urllib.request import Request, urlopen

log = logging.getLogger("nexus.generator")
MODEL = "qwen3:1.7b"
SLOT = BoundedSemaphore(1)


def configured():
    return bool(os.getenv("NEXUS_GENERATOR_URL"))


def generate(facts, endpoint):
    payload = {
        "model": MODEL,
        "stream": False,
        "think": False,
        "system": (
            "Redacta un resumen breve en espanol de un escenario vial hipotetico. "
            "Usa solo los datos proporcionados. No inventes cifras, nombres, tiempos "
            "ni flujo vehicular. No cambies las medidas recomendadas. "
            "Indica que no son observaciones de trafico real."
        ),
        "prompt": json.dumps(facts, ensure_ascii=False),
        "options": {"temperature": 0.1, "num_ctx": 4096, "num_predict": 180},
        "keep_alive": "5m",
    }
    request = Request(endpoint, data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=30) as response:
        data = json.loads(response.read(262144))
    if data.get("done") is not True or data.get("model") != MODEL:
        raise ValueError("Unexpected generator response")
    return data["response"]


def report(analysis, decisions, runner=generate):
    results = analysis["results"]
    facts = {
        "is_simulated": True,
        "directions": len(results),
        "lost_connections": sum(r["lost_connection"] for r in results),
        "no_route_after": sum(r["after"] is None for r in results),
        "impact_counts": {level: sum(r["impact"] == level for r in results)
                          for level in ("high", "medium", "low", "unknown")},
        "actions": sorted({r["action"] for r in decisions["recommendations"]}),
    }
    fallback = (
        f"Escenario simulado: {facts['directions']} sentidos evaluados; "
        f"{facts['lost_connections']} conexiones perdidas y "
        f"{facts['no_route_after']} sentidos sin ruta posterior. "
        "Consultar las medidas de revision y verificar condiciones de campo. "
        "No representa trafico real."
    )
    output = {"summary": fallback, "source": "rules", "model": None,
              "requires_review": False}
    endpoint = os.getenv("NEXUS_GENERATOR_URL")
    if not endpoint or not SLOT.acquire(blocking=False):
        return output
    try:
        note = runner(facts, endpoint).strip()
        if not note or len(note) > 1500 or "<think>" in note.lower():
            raise ValueError("Invalid summary")
        return {"summary": note, "source": "qwen", "model": MODEL,
                "requires_review": True}
    except Exception:
        log.warning("Generator unavailable; using computed summary", exc_info=True)
        return output
    finally:
        SLOT.release()
