# Veridrift API (FastAPI + in-process durable worker). Build context: repository root.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production
WORKDIR /srv/apps/api
COPY apps/api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --retries 10 --timeout 120 -r requirements.txt
COPY apps/api/ ./
# Synthetic fixture (fictional, safe to ship). Official organiser data is mounted read-only at runtime, never baked in.
COPY data/fixtures /srv/data/fixtures
RUN mkdir -p /srv/data/raw /srv/outputs var && useradd --system --uid 10001 veridrift && chown -R veridrift /srv/apps/api/var /srv/outputs
USER veridrift
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=5 CMD python -c "import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health',timeout=4).status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--timeout-keep-alive", "75"]
