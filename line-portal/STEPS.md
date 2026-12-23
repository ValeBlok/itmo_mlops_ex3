# Пошаговая инструкция (всё делается вручную)

Все команды — из папки `line-portal`, в одном терминале, где задан `KUBECONFIG`.

```bash
cd ~/my/vadim_course/itmo_mlops_ex3/line-portal
echo $KUBECONFIG          # не пусто
kubectl -n itmo-student-05 get pods   # без ошибки доступа
```

---

## Шаг 1. Собрать и запушить 3 образа (~5–10 минут)

Docker Desktop должен быть запущен, `docker login` уже сделан.

```bash
docker buildx build --platform linux/amd64 --progress=plain \
  -f kb-mcp/Dockerfile -t valyadocker/line-kb-mcp:4 --push . 2>&1 | tee report/build-kb-mcp.log

docker buildx build --platform linux/amd64 \
  -f portal/Dockerfile -t valyadocker/line-portal:5 --push .

docker buildx build --platform linux/amd64 \
  -f cloud-mock/Dockerfile -t valyadocker/line-cloud-mock:1 --push .
```

✅ В `report/build-kb-mcp.log` должно быть: проверка корпуса (`records: 36`, `unique_ids: 35`, `sections: 6`, `paths: 12`, `corpus_sha256`), затем `OK` от сборки индекса.
❌ Если сборка упала — пришлите мне последние 30 строк лога.

> Если поменяли код — собирайте с новым тегом (`:2`) и поменяйте тег в `deploy/*.yaml`.

---

## Шаг 2. Локальная модель (первый запуск ~5–15 минут: качается образ Ollama и модель ~1 ГБ)

```bash
kubectl -n itmo-student-05 apply -f deploy/llm-local.yaml
kubectl -n itmo-student-05 get pods -w          # ждём llm-local … 1/1 Running, выход: Ctrl+C
```

Посмотреть, как качается модель (и сохранить digest для отчёта):
```bash
kubectl -n itmo-student-05 logs deploy/llm-local -c prepare-model | tee report/llm-prepare.log
```

Проверить, что модель отвечает. **Терминал 2:**
```bash
kubectl -n itmo-student-05 port-forward svc/llm-local 11434:11434
```
**Терминал 1:**
```bash
curl -s http://127.0.0.1:11434/api/tags
curl -s http://127.0.0.1:11434/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"line-local","messages":[{"role":"user","content":"Какого цвета снег? Одним словом."}],"max_tokens":16,"stream":false}' \
  | tee report/llm-generation.json
```
✅ В ответе есть `"content":"Белый"` (или похоже). Первый ответ может идти ~30–60 с — модель загружается в память.

Проверить, что веса переживают пересоздание Pod:
```bash
kubectl -n itmo-student-05 delete pod -l app=llm-local
kubectl -n itmo-student-05 get pods -w                    # ждём новый Running
kubectl -n itmo-student-05 logs deploy/llm-local -c prepare-model | tee report/llm-restart.log
```
✅ В логе: `Модель line-local уже на диске — копировать ничего не нужно`. Повторите `curl` генерации (port-forward придётся перезапустить). Закройте port-forward (Ctrl+C).

---

## Шаг 3. Ключ llm7 (пропустить, если ключа нет)

Без секрета портал ходит в llm7 анонимно (маленький общий лимит, раз в час восстанавливается).
Если ключ всё-таки появился:
```bash
printf 'LLM7 token: '; IFS= read -rs K; printf '\n'
printf '%s' "$K" | kubectl -n itmo-student-05 create secret generic llm7 --from-file=LLM7_API_KEY=/dev/stdin
unset K
```
После создания/смены секрета: `kubectl -n itmo-student-05 rollout restart deploy/portal`.

---

## Шаг 4. MCP-сервер и портал

```bash
kubectl -n itmo-student-05 apply -f deploy/kb-mcp.yaml -f deploy/portal.yaml
kubectl -n itmo-student-05 rollout status deploy/kb-mcp
kubectl -n itmo-student-05 rollout status deploy/portal
kubectl -n itmo-student-05 get pods,svc | tee report/k8s-state.txt
```

Независимая проверка MCP (tools/list, tools/call, ошибка несуществующей редакции):
```bash
kubectl -n itmo-student-05 exec deploy/portal -- python scripts/mcp_check.py | tee report/mcp-check.txt
```
✅ В конце `ИТОГ: OK`.

Оценка поиска по контрольным вопросам:
```bash
kubectl -n itmo-student-05 exec deploy/portal -- python scripts/eval_search.py | tee report/eval-search.txt
```
✅ Цель — все `PASS`. Если есть `FAIL` — пришлите мне вывод, подкручу синонимы.

---

## Шаг 5. Открыть портал

**Терминал 2:**
```bash
kubectl -n itmo-student-05 port-forward svc/portal 8080:8000
```
Открыть в браузере **http://localhost:8080**.

Проверить руками (и сделать скриншоты в `report/`):
1. Поиск «закрытый канал подписчики» → до 5 карточек с ID, версией, статусом, путём, выдержкой.
2. Дерево слева: раздел → подраздел → редакция; клик открывает документ.
3. Открыть http://localhost:8080/docs/M-05/2.0#s01 и http://localhost:8080/docs/M-05/1.1 (жёлтая плашка «АРХИВ»).
4. Вопрос «Почему комитет оставил прежний размер пилота?» → кнопка «Спросить». В карточке ответа видны маршрут (cloud / local / search_only), причина и источники-ссылки.

---

## Шаг 6. Контрольные вопросы К01–К08

В браузере (для скриншотов): К02 — с галочкой «архив», К03 — «черновики», К01 повторить с подразделом «Чаты и каналы / Группы и каналы».

Все сразу скриптом:
```bash
kubectl -n itmo-student-05 exec deploy/portal -- python scripts/run_control_questions.py | tee report/control-run.txt
```
Смотрите поле маршрута: нужно, чтобы хотя бы часть ответов пришла через `cloud`. Если везде `cloud_quota` / `cloud_paused:quota` — анонимный лимит llm7 кончился; это тоже корректное поведение (ответ дала локальная модель), но для отчёта повторите через час, когда лимит восстановится:
```bash
kubectl -n itmo-student-05 rollout restart deploy/portal    # сбросить паузу облака
kubectl -n itmo-student-05 exec deploy/portal -- python scripts/run_control_questions.py K01 K04 DEMO | tee report/control-cloud.txt
```

---

## Шаг 7. Испытания сбоев (имитатор облака)

```bash
kubectl -n itmo-student-05 apply -f deploy/test-stand.yaml
kubectl -n itmo-student-05 rollout status deploy/cloud-mock
kubectl -n itmo-student-05 rollout status deploy/portal-mock
kubectl -n itmo-student-05 exec deploy/portal-mock -- python scripts/failover_demo.py | tee report/failover.txt
```
Сценарии внутри: штатно → 429 → пауза → восстановление → облако снова; квота; 5xx; таймаут; битый ответ; неверный ключ; приватный режим; вопрос без материалов. ✅ В конце все `PASS` (или `PASS*`, см. пояснение в выводе). Занимает ~5–10 минут.

**Скриншот «429 в портале»** (как в задании): терминал 2 — `kubectl -n itmo-student-05 port-forward svc/portal-mock 8081:8000`, браузер http://localhost:8081. Терминал 1:
```bash
kubectl -n itmo-student-05 exec deploy/portal-mock -- python -c "import httpx;print(httpx.post('http://cloud-mock:8000/control',json={'mode':'429','retry_after':30}).text)"
```
Задайте вопрос в портале → маршрут `local`, причина `cloud_rate_limit`, ссылки на месте.

**Обе модели недоступны → search_only:**
```bash
kubectl -n itmo-student-05 exec deploy/portal-mock -- python -c "import httpx;print(httpx.post('http://cloud-mock:8000/control',json={'mode':'503'}).text)"
kubectl -n itmo-student-05 scale deploy/llm-local --replicas=0
```
Задайте вопрос на http://localhost:8081 → маршрут `search_only`, показаны найденные фрагменты. Скриншот. Вернуть модель:
```bash
kubectl -n itmo-student-05 scale deploy/llm-local --replicas=1
```

Журнал (JSON, без текстов вопросов и ключей):
```bash
kubectl -n itmo-student-05 logs deploy/portal-mock | tail -30 | tee report/portal-log.jsonl
```

---

## Шаг 8. Замер ресурсов

Во время ответа локальной модели (задайте вопрос в приватном режиме):
```bash
kubectl -n itmo-student-05 top pods | tee report/top-pods.txt
```
Если ошибка «Metrics API not available» — так и напишите в отчёте.

---

## Шаг 9. Отчёт

Всё, что сохранялось через `tee`, уже лежит в `report/`. Добавьте скриншоты. Список — в [plan/10-report.md](plan/10-report.md). Отчёт-текст могу написать по этим файлам.

---

## Шаг 10. Уборка после сдачи

```bash
kubectl -n itmo-student-05 delete -f deploy/test-stand.yaml -f deploy/portal.yaml -f deploy/kb-mcp.yaml -f deploy/llm-local.yaml
kubectl -n itmo-student-05 delete secret llm7 --ignore-not-found
docker rmi valyadocker/line-kb-mcp:4 valyadocker/line-portal:5 valyadocker/line-cloud-mock:1
docker builder prune -a
```
`llm-local.yaml` удаляет и PVC вместе с моделью — на Mac модели не было вовсе.

---

## Если что-то не так

| Симптом | Что сделать |
|---|---|
| Pod `Pending` | `kubectl -n itmo-student-05 describe pod <имя>` → пришлите блок Events (квота / PVC) |
| `ImagePullBackOff` | Образ не запушен или имя с опечаткой; репозиторий на Docker Hub должен быть Public |
| `llm-local` перезапускается, `OOMKilled` | Пришлите `kubectl -n itmo-student-05 describe pod -l app=llm-local` |
| init `pull-model` висит / ошибка сети | У подов нет интернета → пишите мне, сделаем вариант с загрузкой модели вручную |
| Портал: «База знаний недоступна» | `kubectl -n itmo-student-05 logs deploy/kb-mcp` |
| Всегда `search_only` с `local_no_citations` | Модель не ставит ссылки [1] — пришлите вывод control-run, поправлю промпт |
