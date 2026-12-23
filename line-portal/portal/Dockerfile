# Сборка из корня line-portal:
#   docker buildx build --platform linux/amd64 -f portal/Dockerfile -t valyadocker/line-portal:4 --push .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY portal/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY portal/app ./app
COPY portal/static ./static
# Скрипты проверки запускаются внутри пода: kubectl exec deploy/portal -- python scripts/...
COPY scripts ./scripts

RUN useradd -u 10001 -M app && chown -R app /app
USER 10001

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
