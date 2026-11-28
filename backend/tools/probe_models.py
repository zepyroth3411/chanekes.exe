"""Run actual provider checks locally; no endpoint or persistent writes."""
import json
from app.services.model_status import model_status, probe_models

if __name__ == "__main__":
    print(json.dumps({"inventory": model_status(), "probe": probe_models()},
                     ensure_ascii=False, indent=2))
