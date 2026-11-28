"""Lightweight status checks without running inference."""
import json
import os
from urllib.parse import urlsplit, urlunsplit
from urllib.request import urlopen
from app.services.decision import MODEL as DECISION_MODEL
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
            "status": "configured_unverified" if os.getenv("NEXUS_DECISION_URL") else "not_configured",
            "inference_verified": False,
        },
        "generator": generator_status(os.getenv("NEXUS_GENERATOR_URL")),
        "fallback": "rules",
    }
