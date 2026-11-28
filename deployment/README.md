# NEXUS Lab

Experimental only. Do not link these services to production or merge into the default branch.

## Generator

Build from deployment/ollama on the experimental branch. Mount a persistent volume at /root/.ollama. The startup script downloads qwen3:1.7b and keeps the server running. Use private networking only. Check /api/tags for the model before testing inference.

## Decision service

Build from deployment/ollaya. Preserve the upstream server entrypoint. Mount a writable volume at /home/ollaya/.ollaya. Run ollaya pull laya:multilingual inside the service after startup. Verify the listening address and permissions before linking a test backend. Official docs: https://ollaya.dev/docs

## Test backend

Use a separate project and a disposable copy of the network data. Configure only the experimental backend:

- NEXUS_GENERATOR_URL=http://ollama.railway.internal:11434/api/generate
- NEXUS_DECISION_URL=http://ollaya.railway.internal:11435/v1/systemone

Names are examples. Confirm private DNS, listener address and model response schema before use. Do not create public domains for the model services. Set resource and spending controls before starting. Both containers use CPU. Image tags are provisional; record tested digests before repeating the experiment. No container has been built or deployed by this change.

## Reproducibility

From backend in the tested virtual environment:

    python -m pip freeze > requirements-local.lock.txt

Keep this snapshot locally; it is platform specific. Capture Python version and model tags with each run. Do not overwrite the existing production requirements with unverified pins.
