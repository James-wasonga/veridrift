# Veridrift API (FastAPI + in-process durable worker). Build context: repository root.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production
WORKDIR /srv/apps/api
COPY apps/api/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --retries 10 --timeout 120 -r requirements.txt
COPY apps/api/ ./
# Synthetic fixture (fictional, safe to ship). Official organiser data is mounted read-only at runtime, never baked in.
COPY data/fixtures /srv/data/fixtures
RUN mkdir -p /srv/data/raw /srv/outputs var && useradd --system --uid 10001 --user-group veridrift \
 && chown -R veridrift:veridrift /srv/apps/api/var /srv/outputs \
 && sed -i 's/\r$//' docker-entrypoint.sh && chmod 0755 docker-entrypoint.sh
# The container starts as root only so the entrypoint can take ownership of a root-owned hosted volume
# (Railway mounts volumes as root); it then drops to the unprivileged 'veridrift' user via setpriv before
# the application starts. The app process never runs as root.
# PORT is provided by the host (Railway); 8000 locally. Single worker: SQLite + in-process durable job worker.
ENV PORT=8000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=5 CMD python -c "import os,urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%s/api/v1/health' % os.environ.get('PORT','8000'),timeout=4).status==200 else 1)"
ENTRYPOINT ["/srv/apps/api/docker-entrypoint.sh"]
