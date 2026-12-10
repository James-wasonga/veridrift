#!/bin/sh
# Veridrift API entrypoint.
# Hosted volumes (e.g. Railway) are mounted root-owned over /srv/apps/api/var. When started as root, give the
# data directory to the unprivileged 'veridrift' user, then drop privileges before starting the app, so the
# application process itself never runs as root. Started as non-root (docker compose, local), it runs as is.
set -eu

DATA_DIR="${VERIDRIFT_DATA_DIR:-/srv/apps/api/var}"
PORT="${PORT:-8000}"

# Logs the identity the API actually runs under (visible in the host's deploy logs), then starts uvicorn.
START='echo "veridrift-api: starting as uid=$(id -u) ($(id -un)), data dir $1"; shift; exec "$@"'
set -- uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1 --timeout-keep-alive 75 \
  --proxy-headers --forwarded-allow-ips='*'

if [ "$(id -u)" = "0" ]; then
  mkdir -p "$DATA_DIR" /srv/outputs
  chown -R veridrift:veridrift "$DATA_DIR" /srv/outputs
  exec setpriv --reuid=veridrift --regid=veridrift --init-groups sh -c "$START" sh "$DATA_DIR" "$@"
fi

exec sh -c "$START" sh "$DATA_DIR" "$@"
