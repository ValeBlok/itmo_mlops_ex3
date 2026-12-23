# 06. Имитатор облака (cloud-mock)

Маленький FastAPI, имитирует OpenAI-совместимый API llm7. Реальный токен не нужен — фиктивный ключ.

## Эндпоинты

- [ ] `GET /v1/models`
- [ ] `POST /v1/chat/completions` — поведение по текущему режиму
- [ ] `POST /control {mode, retry_after?, delay_s?}` и `GET /control` — переключение режима
- [ ] `GET /last-request` — последний входящий JSON (проверить, что уходит только синтетика/разрешённые данные; ключ замаскирован)
- [ ] `/healthz`

## Режимы

- [ ] `ok` — 200, детерминированный ответ со ссылками [1] (проверка возврата в облако)
- [ ] `429` — с `Retry-After` (секунды; отдельно вариант с HTTP-датой) и без него
- [ ] `quota` — 429/403 с телом квоты (`insufficient_quota` / как документирует llm7)
- [ ] `503` — 5xx
- [ ] `delay` — задержка дольше 8 с (таймаут)
- [ ] `broken` — невалидный JSON / пустой `content`
- [ ] `401` — неверный ключ

## Подключение

- [ ] Отдельный Deployment+Service `cloud-mock:8000`, ресурсы `25m/32Mi` → `100m/64Mi`
- [ ] Отдельная конфигурация портала для испытаний: ConfigMap `portal-config-mock` с `CLOUD_BASE_URL=http://cloud-mock:8000/v1` и фиктивным ключом
      (переключение: `kubectl set env` / смена ConfigMap + `rollout restart`)
- [ ] (опц.) Kustomize overlay `deploy/overlays/mock`

## Каркас

```
cloud-mock/
├── app/main.py
├── requirements.txt
└── Dockerfile
```
