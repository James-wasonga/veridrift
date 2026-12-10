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
| 2 | Code changes for hosting (PORT, volume ownership, proxy headers, access key UI) | done, pushed (`77280f8`, `9a3d0cd`) |
| 3 | Railway and Vercel CLI login | done |
| 4 | Railway project, service, volume, variables, domain | done: healthy at https://veridrift-api-production.up.railway.app/api/v1/health |
| 5 | Vercel project, root dir, `API_ORIGIN`, domain | done: https://veridrift-gilt.vercel.app (note: `veridrift.vercel.app` is someone else's project) |
| 6 | CORS + seeding the synthetic fixture + first research run | done: fixture imported (8 s), baseline runs completed, CORS = Vercel domain only |
| 7 | GitHub-triggered deploy verified on both platforms | done: `eb70841` and `6895eed` deployed by both platforms from the push (Vercel source=git) |
| 8 | LLM council (Anthropic key) | **pending the user**: key + cost approval (the deterministic council is live and labelled) |
| 9 | Docs (README, docs/DEPLOYMENT.md, BUILD_STATUS.md) + compliance checks | done (see the commits below) |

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
- 2026-12-10: Railway build from `a7292f4` succeeded. Migrations ran on the volume. Health 200 (production, auth required, signing configured). No key -> 401; bad key on admin route -> 403; `/auth/session` anonymous -> public.
- 2026-12-10: fixture import counts match a fresh local import exactly (24 companies, 15,500 price rows, 971 docs, 3,432 passages, 2,699 claims).
- Docker image not built locally, because Docker Desktop is not running. The first Railway build was the container test, and it passed.
- 2026-12-10: `eb70841` was pushed. Railway SUCCESS and Vercel READY (source=git) for that commit, triggered by GitHub. The log shows `starting as uid=10001 (veridrift)`. All 12 web routes and the `/api/v1/*` proxy return 200 via Vercel. The dataset and run survived the redeploy.
- 2026-12-10: Vercel's external rewrite hides the visitor IP (the API sees Vercel egress IPs), so anonymous requests could exhaust the judges' mutation allowance. Fixed in `6895eed`: the key is checked first, and denied attempts use a separate bucket. 104 tests passed.
- 2026-12-10: `6895eed` was deployed by both platforms from the push. The data survived a second redeploy. CORS allows only the Vercel origin.
- 2026-12-10: Playwright against production, with the admin key from env: **12/12 passed** (research run, citations, council, poisoned/signed shock, exports + ledger + tamper demo, all screens + Hindi, filters, offline state, theme, upload validation, mobile).
- 2026-12-10: API checks via Vercel. Judge -> import 403, judge -> sign 403, anonymous shock 401. Judge role probe OK. Re-import `created:false`. Unverified allegation -> pending_verification. Hypothetical -> labelled.
- 2026-12-10: a 6 MB upload through Vercel reached the API (415 bad_zip). The bundle scan found no tokens, signing key, backend URL or localhost. `.env`, the handbook PDF and `.git` all return 404 on both hosts.

## Railway resources (IDs are not secret)

- Project `Veridrift` `d15c01bf-0781-47f0-929b-33047ee6efc2`, environment `production` `4f6605f6-2d24-4aae-a8a0-cc7b3bc4a9ac`
- Service `veridrift-api` `3fa6e53c-c140-4f2f-837f-977f0b4856af`. Source: GitHub `James-wasonga/veridrift` `main`, Dockerfile `apps/api/Dockerfile`, root directory = repo root
- Volume `veridrift-api-volume` `e0ea68f5-afbf-4475-af28-5a4f19948cbf` mounted at `/srv/apps/api/var` (5 GB, Hobby)
- Settings: healthcheck `/api/v1/health` (timeout 300 s), restart ON_FAILURE (10 retries), 1 replica, no sleep, 20 s drain
- Variables (names only): APP_ENV, PORT=8000, DATABASE_URL, REQUIRE_AUTH=true, ADMIN_TOKEN, JUDGE_TOKEN, SCENARIO_SIGNING_KEY, LLM_PROVIDER, LLM_MODEL, LLM_EFFORT, LLM_TIMEOUT_SECONDS, LLM_MAX_CONCURRENCY, MUTATION_RATE_LIMIT_PER_MINUTE, RAILWAY_DOCKERFILE_PATH
- An unrelated older project `peaceful-upliftment` exists in the account. It was left untouched.

## Vercel resources (IDs are not secret)

- Project `veridrift` `prj_azew2fqrDYPVSHeRhl1AfPOvDLUj` (team `jameswasongas-projects`, Hobby)
- Git: GitHub `James-wasonga/veridrift`, production branch `main`, root directory `apps/web`, framework nextjs, Node 22.x, install `npm ci`
- Env: `API_ORIGIN` (production + preview) = the Railway URL. It is a build-time server value used only in the rewrite table.
- `.vercel/` is git-ignored. The `.env.local` and `.gitignore` edits that `vercel link` made were reverted or removed (they were already covered).

## Commits

- Before deployment work: `7db89a7` (main)
- `77280f8` build(api): Railway-ready image (PORT, volume ownership, proxy headers)
- `9a3d0cd` feat: access key entry for judges and admins
- `a7292f4` docs: status log
- `eb70841` build(api): log runtime uid (first GitHub-triggered deploy on both platforms)
- `6895eed` fix(security): key checked before rate limit (second GitHub-triggered deploy)

## Next action

Optional, the user's decision: add `ANTHROPIC_API_KEY` in Railway → veridrift-api → Variables (the user does this, not the assistant). Then run a controlled single-company LLM council test (about $0.30), verify the five roles ran on the model, and decide whether to run the full 24 companies (estimated at a few dollars; see DEPLOYMENT.md → Costs).
