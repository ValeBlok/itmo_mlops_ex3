# Сборка из корня line-portal:
#   docker buildx build --platform linux/amd64 -f cloud-mock/Dockerfile -t valyadocker/line-cloud-mock:1 --push .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY cloud-mock/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY cloud-mock/app ./app
RUN useradd -u 10001 -M app && chown -R app /app
USER 10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
