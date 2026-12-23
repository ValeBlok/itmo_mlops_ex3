# Сборка из корня line-portal:
#   docker buildx build --platform linux/amd64 -f kb-mcp/Dockerfile -t valyadocker/line-kb-mcp:3 --push .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY kb-mcp/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY kb-mcp/app ./app
COPY data/kb.json ./data/kb.json

# Проверка корпуса + сборка индекса на этапе сборки образа (версия образа = версия корпуса).
# Если корпус не прошёл проверку — сборка упадёт с понятной ошибкой.
RUN python -m app.validate data/kb.json && python -m app.build_index data/kb.json index/kb.sqlite

RUN useradd -u 10001 -M app && chown -R app /app
USER 10001

ENV KB_PATH=/app/index/kb.sqlite PORT=8000
EXPOSE 8000
CMD ["python", "-m", "app.server"]
