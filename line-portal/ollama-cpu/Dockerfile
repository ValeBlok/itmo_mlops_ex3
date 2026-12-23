# CPU-образ Ollama: тот же бинарник, что в официальном образе, но без GPU-библиотек (CUDA/ROCm/Vulkan)
# и без AMX-сборки CPU-движка (она переупаковывает веса и раздувает память выше лимита пода).
# Сборка из корня line-portal:
#   docker buildx build --platform linux/amd64 --progress=plain -t valyadocker/ollama-cpu:1 --push ollama-cpu/
ARG OLLAMA_TAG=latest
FROM ollama/ollama:${OLLAMA_TAG} AS src
RUN cd /usr/lib/ollama \
    && rm -rf cuda* rocm* vulkan* mlx* libggml-cpu-sapphirerapids* \
    && echo "=== оставшиеся библиотеки ===" && ls -la /usr/lib/ollama \
    && echo "=== размер ===" && du -sh /usr/lib/ollama /usr/bin/ollama \
    && echo "=== версия ===" && (/usr/bin/ollama --version || true)

FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=src /usr/bin/ollama /usr/bin/ollama
COPY --from=src /usr/lib/ollama /usr/lib/ollama
ENV OLLAMA_HOST=0.0.0.0:11434
EXPOSE 11434
ENTRYPOINT ["/usr/bin/ollama"]
CMD ["serve"]
