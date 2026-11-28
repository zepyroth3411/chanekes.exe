FROM ollama/ollama:0.40.19
ENV OLLAMA_HOST=[::]:11434 \
    OLLAMA_MODELS=/root/.ollama/models \
    OLLAMA_NUM_PARALLEL=1 \
    OLLAMA_MAX_LOADED_MODELS=1 \
    OLLAMA_KEEP_ALIVE=5m
COPY start.sh /usr/local/bin/nexus-start
RUN chmod +x /usr/local/bin/nexus-start
EXPOSE 11434
ENTRYPOINT ["/bin/sh", "/usr/local/bin/nexus-start"]
