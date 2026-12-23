# 03. Локальная модель на CPU (Ollama + PVC, как у Константина)

Модель: **qwen2.5:1.5b** (Q4, ~1 ГБ) — без режима рассуждений, нормально понимает русский.
Образ: официальный `ollama/ollama:<версия>` — **ничего не собираем на Mac**.
Веса лежат на PVC и переживают пересоздание Pod.

Для портала: `LOCAL_BASE_URL=http://llm-local:11434/v1`, `LOCAL_MODEL=qwen2.5:1.5b`.

## Манифест `deploy/llm-local.yaml`

- [ ] PVC `llm-models`, 5Gi, ReadWriteOnce (StorageClass по умолчанию)
- [ ] Deployment `llm-local`: `replicas: 1`, `strategy: Recreate`, `automountServiceAccountToken: false`
- [ ] **initContainer `pull-model`** (тот же образ ollama):
      запускает `ollama serve` во временном режиме → ждёт ответа → если модели нет, `ollama pull qwen2.5:1.5b` → печатает digest модели (`ollama show`) → завершается.
      При рестарте модель уже на диске, повторно не качается.
- [ ] Основной контейнер `ollama serve`, порт 11434, том PVC в `/root/.ollama`
- [ ] env: `OLLAMA_HOST=0.0.0.0:11434`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_QUEUE=1`,
      `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_CONTEXT_LENGTH=2048`, `OLLAMA_KEEP_ALIVE=-1`, `CUDA_VISIBLE_DEVICES=""`
- [ ] resources: requests `750m / 1536Mi`, limits `2 / 2304Mi`; нет `nvidia.com/gpu`
- [ ] startupProbe и readinessProbe: `GET /api/tags`; livenessProbe: `GET /`
      (у Ollama нет `/health` — в отчёте указать замену)
- [ ] Service ClusterIP `llm-local:11434`

## Параметры генерации (передаёт портал в запросе)

- [ ] `max_tokens` 160, `temperature` 0.1–0.2, `stream: false`

## Проверка (сохранить в report/)

- [ ] `kubectl logs deploy/llm-local -c pull-model` — модель скачана, digest записан
- [ ] port-forward → `GET /api/tags` → короткая генерация через `/v1/chat/completions`
- [ ] `kubectl delete pod -l app=llm-local` → новый Pod не качает модель заново и отвечает
- [ ] `kubectl top pod` во время генерации, нет OOMKilled

## Уборка

`kubectl -n itmo-student-05 delete -f deploy/llm-local.yaml` удаляет Deployment, Service и PVC вместе с весами. На Mac ничего не остаётся.
