#!/bin/sh
set -eu
ollama serve &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' TERM INT EXIT
for i in $(seq 1 60); do
    if OLLAMA_HOST=127.0.0.1:11434 ollama list >/dev/null 2>&1; then
        OLLAMA_HOST=127.0.0.1:11434 ollama pull qwen3:1.7b
        wait "$pid"
        exit $?
    fi
    sleep 1
done
exit 1
