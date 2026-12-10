# Veridrift production deployment: status log

Resumable record of the Railway (API) + Vercel (web) deployment. **Never record secret values here.**
Last updated: 2026-12-10

## Target

| Piece | Platform | Name | Source |
|---|---|---|---|
| API (FastAPI + durable worker, SQLite WAL/FTS5) | Railway | project `Veridrift`, service `veridrift-api` | GitHub `James-wasonga/veridrift`, branch `main`, Dockerfile `apps/api/Dockerfile`, build context = repo root |
| Database | Railway volume | mounted at `/srv/apps/api/var` | `DATABASE_URL=sqlite:////srv/apps/api/var/veridrift.db` |
| Web (Next.js 16) | Vercel | project `veridrift` | same repo, branch `main`, root directory `apps/web` |

## Stages

| # | Stage | Status |
|---|---|---|
| 1 | Inspect repository and deployment configuration | done |
| 2 | Code changes for hosting (PORT, volume ownership, proxy headers, access key UI) | done locally, not yet pushed |
| 3 | Railway and Vercel CLI login | waiting for the user |
| 4 | Railway project, service, volume, variables, domain | pending |
| 5 | Vercel project, root dir, `API_ORIGIN`, domain | pending |
| 6 | CORS + seeding the synthetic fixture + first research run | pending |
| 7 | GitHub-triggered deploy verified on both platforms | pending |
| 8 | LLM council (Anthropic key) | pending: needs the user's key and approval of the cost |
| 9 | Docs (README, docs/DEPLOYMENT.md, BUILD_STATUS.md) + compliance checks | pending |

## Decisions (non-sensitive)

- **SQLite kept** with a Railway volume. The service runs 1 replica, because Railway volumes cannot be used with replicas and the in-process worker plus SQLite are designed for a single process.
- **The volume is mounted root-owned on Railway.** Instead of `RAILWAY_RUN_UID=0`, which would run the app as root, the image starts as root only long enough to `chown` the data dir. `docker-entrypoint.sh` then drops to uid 10001 (`veridrift`) via `setpriv`, so the app itself never runs as root.
- **The API listens on `$PORT`.** Railway provides it; it defaults to 8000.
- **uvicorn runs with `--proxy-headers`.** The per-IP mutation rate limit then sees the real client IP behind the Railway and Vercel proxies.
- **Judges and admins enter their key in the UI.** They use the new **Access key** control in the top bar. The key is kept in tab `sessionStorage` and sent as `X-Veridrift-Key`. No token is ever placed in the frontend build or in `NEXT_PUBLIC_*`.
- **A new endpoint reports a key's role.** `GET /api/v1/auth/session` returns the role for a presented key and never echoes the key; its rate limit applies only when a key is presented.
- **Vercel limits were checked in its docs.** External rewrites time out after 120 s. Whether the 4.5 MB body limit applies to rewrites is undocumented, so dataset uploads through Vercel must be tested. Admin imports can go directly to the Railway URL.
- **Railway config-as-code (`railway.json`) is deprecated** and only supported until 2027-01-01. Service settings are therefore configured on the service itself, not in a repo file.

## Files changed (stage 2)

- `apps/api/Dockerfile`: `$PORT`, entrypoint, healthcheck on `$PORT`
- `apps/api/docker-entrypoint.sh` (new)
- `apps/api/app/security.py`, `apps/api/app/routers/health.py`: role probe endpoint
- `apps/api/tests/test_council.py`: role probe test
- `apps/web/src/components/AccessKey.tsx` (new), `AppShell.tsx`, `ui/index.tsx`, `lib/api.ts`

## Verification log

- 2026-12-10: backend ruff clean, pytest 103 passed; web eslint clean, tsc clean.
- Docker image not built locally, because Docker Desktop is not running. The first Railway build is the container test.

## Commits

- Before deployment work: `7db89a7` (main)

## Next action

The user runs `railway login` and `vercel login`. Then: create the Railway project and service from GitHub.
