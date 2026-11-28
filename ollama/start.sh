#!/bin/sh
set -eu
ollama serve &
server=$!
trap 'kill "$server" 2>/dev/null || true; wait "$server" 2>/dev/null || true; exit 0' INT TERM
export OLLAMA_HOST=127.0.0.1:11434
attempt=0
until ollama list >/dev/null 2>&1; do
    kill -0 "$server" || exit 1
    attempt=$((attempt + 1))
    [ "$attempt" -lt 60 ] || exit 1
    sleep 1
done
ollama show qwen3:1.7b >/dev/null 2>&1 || ollama pull qwen3:1.7b
printf '%s\n' 'NEXUS model ready: qwen3:1.7b'
wait "$server"
