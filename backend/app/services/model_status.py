"""Lightweight status checks without running inference."""
import json
import os
from urllib.parse import urlsplit, urlunsplit
from urllib.request import urlopen
from app.services.decision import MODEL as DECISION_MODEL, experimental_enabled
from app.services.generator import MODEL as GENERATOR_MODEL


def generator_status(endpoint, opener=urlopen):
    result = {"model": GENERATOR_MODEL, "status": "not_configured",
              "inference_verified": False}
    if not endpoint:
        return result
    result["status"] = "unreachable"
    try:
        parts = urlsplit(endpoint)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ValueError("Invalid endpoint")
        url = urlunsplit((parts.scheme, parts.netloc, "/api/tags", "", ""))
        with opener(url, timeout=2) as response:
            data = json.loads(response.read(262144))
        names = {entry.get("name") for entry in data["models"]}
        result["status"] = "installed" if GENERATOR_MODEL in names else "not_installed"
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return result


def model_status():
    return {
        "decision": {
            "model": DECISION_MODEL,
            "status": ("configured_unverified" if experimental_enabled() else "skipped") if os.getenv("NEXUS_DECISION_URL") else "not_configured",
            "experimental_enabled": experimental_enabled(),
            "inference_verified": False,
        },
        "generator": generator_status(os.getenv("NEXUS_GENERATOR_URL")),
        "fallback": "rules",
    }


def probe_models():
    """Run a bounded synthetic check; never modify the road network."""
    from time import monotonic
    from app.services.decision import choose, SLOT as decision_slot
    from app.services.generator import generate, SLOT as generator_slot

    if not PROBE_LOCK.acquire(blocking=False):
        return {"status": "busy"}
    try:
        output = {}
        item = {"after": {"distance_m": 100, "weighted_cost": 110},
                "before": {"distance_m": 100, "weighted_cost": 100},
                "impact": "low", "lost_connection": False, "new_status": "congested"}
        for key, model, env, slot, runner in (
            ("decision", DECISION_MODEL, "NEXUS_DECISION_URL", decision_slot, lambda endpoint: choose(item, endpoint)),
            ("generator", GENERATOR_MODEL, "NEXUS_GENERATOR_URL", generator_slot,
             lambda endpoint: generate({"is_simulated": True, "directions": 1,
                 "lost_connections": 0, "actions": ["monitor"]}, endpoint)),
        ):
            endpoint = os.getenv(env)
            result = {"model": model, "status": "not_configured", "inference_verified": False}
            if key == "decision" and endpoint and not experimental_enabled():
                result.update(status="skipped", reason="experimental_disabled")
            elif endpoint and not slot.acquire(blocking=False):
                result.update(status='busy')
            elif endpoint:
                start = monotonic()
                try:
                    value = runner(endpoint)
                    if key == "generator" and (not value.strip() or len(value) > 1500):
                        raise ValueError("Invalid summary")
                    result.update(status="completed", inference_verified=True, sample=value)
                except Exception as exc:
                    result.update(status="error", error_type=type(exc).__name__)
                finally:
                    slot.release()
                result["elapsed_ms"] = round((monotonic() - start) * 1000)
            output[key] = result
        return {"status": "completed", **output, "simulation": True, "persisted": False}
    finally:
        PROBE_LOCK.release()


from threading import Lock
PROBE_LOCK = Lock()
