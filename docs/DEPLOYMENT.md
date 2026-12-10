# Deploying Veridrift (Railway + Vercel)

Production runs as two services, both deployed automatically from GitHub `main`:

| | URL |
|---|---|
| Web app (Vercel) | https://veridrift-gilt.vercel.app |
| API (Railway) | https://veridrift-api-production.up.railway.app |
| Health | https://veridrift-api-production.up.railway.app/api/v1/health |
| API reference (OpenAPI) | https://veridrift-api-production.up.railway.app/docs |

> `veridrift.vercel.app` (without `-gilt`) is **not** this project. Vercel assigned `veridrift-gilt.vercel.app`
> because the shorter name belongs to another account.

The progress log of the initial deployment, with resource IDs, is in [DEPLOYMENT_STATUS.md](DEPLOYMENT_STATUS.md).

## Architecture

```
Browser ──HTTPS──> Vercel (Next.js 16, apps/web)
                     │  same-origin /api/v1/*  (next.config.ts rewrite, API_ORIGIN baked in at build)
                     ▼
                   Railway service veridrift-api (FastAPI + in-process durable worker, 1 replica)
                     │
                     ▼
                   Railway volume  /srv/apps/api/var
                     ├─ veridrift.db (+ -wal, -shm)   SQLite, WAL, FTS5
                     └─ uploads/                        extracted dataset uploads
```

- The browser only ever calls the Vercel origin. Vercel forwards `/api/v1/*` to Railway, so CORS is not needed by
  the app; `CORS_ORIGINS` is still set to the Vercel domain as a safeguard.
- **One replica**: SQLite and the in-process job worker are single-process by design, and Railway volumes cannot
  be attached to replicated services. Research runs are persisted jobs; a run interrupted by a redeploy is
  recovered as stale and retried on the next start (`recover_stale_runs`).

## Railway (API)

| Setting | Value |
|---|---|
| Project / environment / service | `Veridrift` / `production` / `veridrift-api` |
| Source | GitHub `James-wasonga/veridrift`, branch `main`, automatic deploys on push |
| Root directory (build context) | repository root (the image needs `apps/api/` **and** `data/fixtures/`) |
| Dockerfile | `apps/api/Dockerfile` (service setting + `RAILWAY_DOCKERFILE_PATH`) |
| Healthcheck | `/api/v1/health`, timeout 300 s |
| Restart policy | on failure, 10 retries |
| Replicas / sleep | 1 / never sleeps |
| Volume | `veridrift-api-volume`, mounted at `/srv/apps/api/var` |
| Public domain | `veridrift-api-production.up.railway.app` → port 8000 |

Railway's config-as-code file (`railway.json`) is deprecated (supported until 2027-01-01), so these settings live on
the service itself rather than in the repository. Every push to `main` rebuilds the API; there are no watch
patterns, because the image depends on files outside `apps/api` (the fixture in `data/fixtures`).

### Container user and the volume

Railway mounts volumes owned by root. Instead of running the whole app as root (`RAILWAY_RUN_UID=0`), the image
starts as root only long enough for `apps/api/docker-entrypoint.sh` to `chown` the data directory, then drops to
the unprivileged `veridrift` user (uid 10001) with `setpriv`. The deploy log shows
`veridrift-api: starting as uid=10001 (veridrift)` on every start.

### Database persistence and migrations

- `DATABASE_URL=sqlite:////srv/apps/api/var/veridrift.db` (four slashes = absolute path) on the volume.
- Alembic migrations run at every start (`app/bootstrap.py`) and are idempotent: `upgrade head` only applies
  missing revisions and never drops or recreates an existing database.
- Dataset import is idempotent by content hash: importing the same fixture again returns `created: false`
  and adds nothing. Deployments never seed data on their own.

## Vercel (web)

| Setting | Value |
|---|---|
| Project | `veridrift` (Hobby) |
| Git | GitHub `James-wasonga/veridrift`, production branch `main`, automatic deploys on push |
| Root directory | `apps/web` |
| Framework / Node | Next.js / 22.x |
| Install / build | `npm ci` / `next build` (default) |
| Production domain | `veridrift-gilt.vercel.app` |

Pushes that only change files outside `apps/web` still trigger a Vercel build (it is fast); this is harmless and keeps
the setup simple.

### Platform limits that matter

- **Proxy timeout: 120 s** for rewrites to an external origin. Every API call the UI makes returns quickly:
  research runs and Shock Lab scenarios are queued jobs that the UI polls; a full fixture import takes ~8 s.
- **Request body size**: Vercel documents a 4.5 MB limit for Functions, but external rewrites are not Functions.
  This was measured: a 6 MB upload through `veridrift-gilt.vercel.app` reached the API, which itself enforces 25 MB.
  For archives near 25 MB, or to avoid the 120 s proxy timeout on a slow link, upload directly to the API
  (*Updating the dataset*).
- **Client address**: behind the Vercel rewrite the API sees Vercel's egress address, not the visitor's. The
  mutation rate limit therefore checks the key **first**: rejected or anonymous attempts are throttled in their
  own bucket and cannot use up the allowance of authorised judges.

## Environment variables

### Railway (`veridrift-api`)

| Name | Value / purpose |
|---|---|
| `APP_ENV` | `production` (disables the published development signing key) |
| `PORT` | `8000` (the public domain targets this port) |
| `DATABASE_URL` | `sqlite:////srv/apps/api/var/veridrift.db` |
| `REQUIRE_AUTH` | `true` |
| `ADMIN_TOKEN` | secret: dataset import/upload, organiser scenario signing, everything a judge can do |
| `JUDGE_TOKEN` | secret: start research runs, submit Shock Lab items, screen text in the firewall |
| `SCENARIO_SIGNING_KEY` | secret: HMAC key for organiser scenario metadata |
| `CORS_ORIGINS` | `https://veridrift-gilt.vercel.app` |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_EFFORT` | `anthropic`, `claude-opus-5-5`, `low` |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_CONCURRENCY` | `60`, `4` |
| `ANTHROPIC_API_KEY` | secret, optional: enables the LLM research council (otherwise a labelled deterministic baseline) |
| `MUTATION_RATE_LIMIT_PER_MINUTE` | `30` |
| `RAILWAY_DOCKERFILE_PATH` | `apps/api/Dockerfile` |

The three secrets were generated with `secrets.token_urlsafe(32)` directly into Railway and have never been printed,
committed or sent to the frontend.

### Vercel (`veridrift`)

| Name | Value |
|---|---|
| `API_ORIGIN` | `https://veridrift-api-production.up.railway.app` (production and preview; build-time, server-side only) |

Nothing is exposed through `NEXT_PUBLIC_*`.

## Access for judges and admins

- Anyone can browse every page and read every result.
- To run research or submit Shock Lab scenarios, click **Access key** in the top bar and paste the **judge** key.
  Dataset import and organiser signing need the **admin** key.
- The key is checked against `GET /api/v1/auth/session`, kept only in that browser tab's `sessionStorage`, and
  sent as `X-Veridrift-Key`. Closing the tab forgets it.
- **Where the keys are**: Railway dashboard → project *Veridrift* → service *veridrift-api* → *Variables*
  (`JUDGE_TOKEN`, `ADMIN_TOKEN`), or `railway variable list` from a linked checkout. Share only the judge key with
  judges, through a private channel (e.g. the submission form's private notes), never in the repository.

## Continuous deployment

```
edit locally → git commit → git push origin main
   ├─ Railway: rebuilds apps/api/Dockerfile, healthchecks /api/v1/health, then switches traffic
   └─ Vercel:  builds apps/web, promotes to veridrift-gilt.vercel.app
```

Variables and the volume persist across deployments. Check a rollout with:

```bash
railway deployment list                 # Railway: status per deployment (commit in the dashboard)
vercel ls veridrift                     # Vercel: deployments, newest first
curl https://veridrift-gilt.vercel.app/api/v1/health
```

## Updating the dataset

The synthetic fixture is baked into the image (`/srv/data/fixtures/synthetic_v1`); import it with the admin key:

```bash
curl -X POST https://veridrift-api-production.up.railway.app/api/v1/datasets/import \
  -H "Content-Type: application/json" -H "X-Veridrift-Key: $ADMIN_TOKEN" -d '{"source":"fixture"}'
```

For the official dataset (once its organisers permit it), zip it and upload it directly to Railway with the admin key.
Direct upload avoids the Vercel proxy's size and time limits; the API accepts up to 25 MB:

```bash
curl -X POST https://veridrift-api-production.up.railway.app/api/v1/datasets/upload \
  -H "X-Veridrift-Key: $ADMIN_TOKEN" -F namespace=official -F file=@official.zip
```

Official data is never committed or baked into the image. Then start a research run from the UI (judge or admin key).
Official and synthetic datasets stay labelled separately throughout the UI.

## Rotating credentials

1. Generate a new value: `python -c "import secrets;print(secrets.token_urlsafe(32))"`.
2. Railway → *veridrift-api* → *Variables* → edit `JUDGE_TOKEN` / `ADMIN_TOKEN` / `SCENARIO_SIGNING_KEY`
   (or `railway variable set NAME=...` from a private shell). Saving redeploys the API (about 2 minutes).
3. Old keys stop working immediately after the redeploy; anyone using the old key gets "Access key required".
4. Rotating `SCENARIO_SIGNING_KEY` invalidates previously signed organiser scenarios (by design).
5. `ANTHROPIC_API_KEY`: rotate in the Anthropic Console, then update the Railway variable.

## Rollback

- **Railway**: dashboard → *veridrift-api* → *Deployments* → choose a previous successful deployment → *Redeploy*
  (or `railway redeploy`). The volume is not rolled back, and migrations only ever move forward. Before rolling
  back across a schema change, check `apps/api/migrations/versions`.
- **Vercel**: dashboard → *veridrift* → *Deployments* → previous production deployment → *Promote to Production*
  (instant, no rebuild).
- Prefer `git revert <commit>` + push for a permanent rollback: both platforms redeploy from `main` automatically.
  Never force-push `main`.

## Backups

Railway → *veridrift-api* → volume → *Backups* lets you schedule or take snapshots. Take one before importing a new
dataset or rolling back across a migration.

## Troubleshooting

| Symptom | Check |
|---|---|
| UI says **API offline** | `curl …railway.app/api/v1/health`. If that fails: `railway logs` (startup or migration error). If it works: the Vercel `API_ORIGIN` value, then redeploy the web app |
| 502 *Application failed to respond* on Railway | The app is not listening on `PORT` (8000), or a deploy is switching over (a few seconds) |
| `PermissionError` / `unable to open database file` | Volume mount path must be `/srv/apps/api/var`; the deploy log should show `uid=10001 (veridrift)` |
| **Access key required** although a key was entered | The key was rotated, or the tab is new (keys are per tab). Re-enter it |
| 429 `rate_limited` | More than 30 mutations a minute from the same address/role; wait a minute |
| Council shows *Deterministic council* | `ANTHROPIC_API_KEY` not set on Railway (expected unless enabled) |
| Vercel build fails | `vercel inspect <deployment-url> --logs`; build locally with `cd apps/web && npm ci && npm run build` |

## Costs

- **Railway Hobby**: $5/month subscription, which includes $5 of usage. Usage is billed by RAM, CPU and volume
  (volume storage costs $0.15/GB-month). One idle API container with a small SQLite database should normally fit
  within the included usage. Check *Usage* in the Railway dashboard.
- **Vercel Hobby**: free, for non-commercial use, within the Hobby limits.
- **Anthropic API** (only if `ANTHROPIC_API_KEY` is set): each council run makes up to 5 model calls (Bull, Bear,
  Quant, Forensic, Judge) per company covered, plus cached repeats. Estimate the cost before running a full
  24-company run with a non-trivial model, and keep `LLM_EFFORT=low` for demos. Token use and cost are recorded per
  call and shown in the Council and Evaluation pages.

## Measured (initial deployment, 2026-12-10)

| Check | Result |
|---|---|
| Fixture import (direct to Railway) | 8 s; counts identical to a fresh local import |
| Baseline research run, 24 companies, deterministic council | 48 s |
| Data after two GitHub-triggered redeploys | dataset and runs still present |
| Playwright suite against production (admin key via env) | 12/12 passed |
| Judge key: import / sign | 403 / 403 (as designed) |
| Anonymous mutation | 401 |
| Shock Lab: poisoned / signed organiser / unverified allegation / hypothetical | rejected / accepted / pending verification / labelled hypothetical |
| Re-import of the same fixture | `created: false`, no duplicates |
| 6 MB upload through Vercel | reached the API (415 for a deliberately invalid zip) |
| Production JS bundle (17 chunks) | no tokens, no signing key, no backend URL, no localhost |
| CORS | only `https://veridrift-gilt.vercel.app` is allowed |
| Runtime user | `uid=10001 (veridrift)` |

Details and commit hashes: [DEPLOYMENT_STATUS.md](DEPLOYMENT_STATUS.md).
