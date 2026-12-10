# Veridrift — BUILD_STATUS

_Last updated: 2026-12-10 (production deployment)_

## Current state
- **Current branch:** main (all nine phases merged)
- **Last successful commit:** 49c3085 (merge feat/08-product-experience)
- **Phase:** 9 complete (release). 10 merged (UI/UX modernization, PR #11). 11: production deployment on Railway + Vercel, live

## Environment inspection (actual)
| Item | Finding |
|---|---|
| OS | Windows 11 Pro, Git Bash + PowerShell |
| Python | 3.13.7 (system); project venv at `apps/api/.venv` |
| Node / npm / pnpm | 22.19.0 / 11.0.0 / available |
| Docker | 29.6.1 (Docker Desktop); images built and stack verified in phase 9 |
| Official dataset | **NOT PROVIDED** — `data/raw/` and `data/instructions/` are empty |
| Evaluator schema | **NOT PROVIDED** |
| LLM credentials | **NONE** — `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` unset; no local Ollama/LM Studio |
| Handbook | Read in full (8 pages). Not committed (organizer material, `.gitignore`d) |

## Blockers (external)
1. Official frozen dataset not present → ingestion is schema-adaptive; all results produced so far use the **clearly labelled synthetic fixture** (`namespace=synthetic`). No synthetic number is official.
2. No LLM API key → agent council runs real provider code when a key is configured; otherwise a **labelled deterministic baseline** is produced and the run is marked `agents_mode=deterministic_baseline` (never presented as LLM multi-agent completion).
3. Evaluator output schema unknown → exports follow spec §9; adapter point in `apps/api/services/export.py`.
4. ~~Deployment~~: **done** with the owner's authorisation on 2026-12-10, at https://veridrift-gilt.vercel.app (see `docs/DEPLOYMENT.md`). The hackathon submission itself remains with the owner.

## Implementation plan (branches, in order)
| # | Branch | Deliverable / gate | Status |
|---|---|---|---|
| 1 | feat/01-foundation | Monorepo scaffold, FastAPI + SQLAlchemy/Alembic, env, health, Next.js UI shell | **done** (7112745, merge b86ad40) |
| 2 | feat/02-frozen-market | Schema-adaptive ingestion, manifest (SHA-256), as-of guard, synthetic fixture, leakage tests | **done** (8985caa, merge 6c26903) |
| 3 | feat/03-evidence-firewall | Passages, claims, citation verification, contradiction, firewall + quarantine, attack tests | **done** (4e94591, merge 67589bd) |
| 4 | feat/04-research-council | Bull/Bear/Quant/Forensic + Judge, provider adapter, validation, retries, cache, job worker | **done** (fc51817, merge 854b24b) |
| 5 | feat/05-calibrated-forecast | Features, purged walk-forward, calibration, Brier, bootstrap uncertainty, exports | **done** (a6f2ee4, merge 44e2eea) |
| 6 | feat/06-risk-governor | Constrained optimiser, validation, backtest Sharpe/MDD, stress tests | **done** (074df40, merge 0826300) |
| 7 | feat/07-shock-ledger | Shock Lab (live judge input), scenario branch, comparisons, hash-chain ledger | **done** (23fc72f, merge 8713d29) |
| 8 | feat/08-product-experience | All screens, citation drawer, beginner mode + Hindi, accessibility, browser tests | **done** (f7f47ef, merge 49c3085) |
| 9 | feat/09-release | Integration, outputs/, README, demo script, deployment config, build + smoke | **done** (9d1378c + status commit, merged with --no-ff) |
| 10 | feat/10-ui-ux-modernization | Modernized interface, guided beginner mode, responsive + accessibility | **done** (merged as PR #11, 7db89a7) |
| 11 | main (deployment) | Railway API + volume, Vercel web, GitHub continuous deployment, judge access keys, online verification | **done** (commits listed in `docs/DEPLOYMENT_STATUS.md`) |

## Completed features
### Phase 1 — foundation (feat/01-foundation, 7112745 → merge b86ad40)
- `apps/api`: FastAPI factory (`app/main.py`), settings (`app/config.py`), SQLAlchemy models for all spec §6 tables + audit/cache (`app/models.py`), Alembic (`migrations/`, auto-upgrade on startup), role auth + rate limiting (`app/security.py`), `/api/v1/health`, `/api/v1/workspace`.
- `apps/web`: Next.js 16.5 / React 19 / Tailwind 4; shell (`src/components/AppShell.tsx`), UI primitives (`src/components/ui`), typed client + `/api/v1` proxy (`next.config.ts`).
- `.env.example`, `.gitignore` (organizer data and handbook excluded).
### Phase 2 — frozen market (feat/02-frozen-market, 8985caa → merge 6c26903)
- `scripts/generate_fixture.py` → `data/fixtures/synthetic_v1/` (SYNTHETIC; 24 cos, 620 visible sessions, cutoff 2033-05-20, 40 sealed sessions in `sealed_evaluator_only/`, labels in `labels_evaluator_only/`).
- `services/ingest.py` (schema-adaptive mapping, manifest, rejections, benchmark/proxy, passages), `services/sanitize.py`, `services/asof.py` (LeakageError guard).
- Routers: `datasets` (import, safe zip upload, manifest), `companies`, `documents`. CLI `scripts/ingest.py --source fixture|official`.
- Web: `/data` ingestion report page.
### Phase 3 — evidence + firewall (feat/03-evidence-firewall, 4e94591 → merge 67589bd)
- `services/evidence.py` (claims, citation verification, derived claims, contradictions, corroboration, price-row passages), `services/firewall.py` (2-stage firewall), `services/firewall_eval.py` (labelled FP/FN), `services/pipeline.py` (post-import processing + FTS5), migration `a1f3c9e2b7d4` (passages_fts).
- Routers: `evidence` (claims, claim detail, contradictions, search, documents list), `firewall` (decisions, summary, evaluation, dry-run screen).
- Fixture run (synthetic): 2,459 claims extracted, 2,445 verified, 240 derived; 26 contradictions; firewall 636 verified / 271 unverified / 46 suspicious / 13 contradicted / 5 quarantined. Labelled evaluation: 73/73 manipulative items handled, 0 reached verified, 0 false positives of 898 legitimate (fixture only — not a security guarantee).
### Phase 4 — research council (feat/04-research-council, fc51817 → merge 854b24b)
- `services/llm.py` (Anthropic SDK 2.18, default `claude-opus-5-5`, effort `low`, cached shared prefix, refusal fallback; OpenAI-compatible; test mock), `services/bundle.py`, `services/features.py`, `services/agents.py`, `services/runs.py`, `services/pipeline_stages.py`, `services/worker.py`, router `runs`.
- Live smoke: full 24-company run via worker completed (mode `deterministic_baseline` — no API key).
### Phase 5 — calibrated forecast (feat/05-calibrated-forecast, a6f2ee4 → merge 44e2eea)
- `services/forecast.py`, `services/forecast_stage.py`, router `forecasts`, `scripts/score_outcomes.py` (evaluator-only).
- Fixture walk-forward (7 folds, 2,016 validation samples): base-rate Brier 0.2499, calibrated logistic 0.24985, skill interval [-0.003, 0.003] → **no reliable skill claimed**; probabilities stay near the base rate (0.46–0.51). This is the honest result on a fixture whose generator has only weak fundamental signal.
- Separate sealed scoring of a committed fixture run (24 forecasts): Brier 0.25104 vs 0.25 for a constant 0.5 — not meaningful at n=24, reported as-is.
### Phase 6 — risk governor (feat/06-risk-governor, 074df40 → merge 0826300)
- `services/portfolio.py`, `services/portfolio_stage.py`, `GET /runs/{id}/portfolio`, configurable constraints in run config.
- Fixture run: SLSQP, 4 holdings, 74% cash (no reliable forecast skill → little conviction), all constraint checks pass. Walk-forward paper backtest 2031-09-16 → 2033-05-20: Sharpe −1.16, max drawdown 13.3% (benchmark Sharpe −0.65, MDD 34.7%). Reported as measured; not a claim of future performance.
### Phase 7 — shock lab + ledger (feat/07-shock-ledger, 23fc72f → merge 8713d29)
- `services/shock.py`, `services/ledger.py`, routers `shocks`, `commitments`, `POST /runs/{id}/replay`.
- Live fixture check of four paths: authenticated −50 bps rate cut → accepted, scenario probabilities shift by ~0.5pp (model has no reliable skill, so calibrated moves are small; raw sensitivity reported separately), portfolio rebalanced within caps; anonymous fraud rumour → pending verification, baseline unchanged; injection → quarantined/rejected; hypothetical order win → labelled HYPOTHETICAL, raw model score up.
- Ledger: baseline, scenario, hypothetical and rejected-shock decisions chained; tamper demo is in-memory only.
### Phase 8 — product experience (feat/08-product-experience, f7f47ef → merge 49c3085)
- 11 screens wired to the API; citation drawer; validated chart palette; English/Hindi beginner mode built from verified claim fields; `GET /runs/{id}/export`, `GET /audit`.
- Playwright uses the locally installed Chrome (`PW_CHANNEL`), no browser download needed.

### Phase 9 — release (feat/09-release, 9d1378c)
- `scripts/build_outputs.py` (fresh isolated DB → import → baseline → 4 shock paths → all exports); `outputs/synthetic_fixture/` labelled in every JSON + `LABEL.txt`; official outputs go to git-ignored `outputs/official/`.
- README (PowerShell run steps, env reference, 8 requirements → code/tests, AI coding assistant disclosure), `docs/DEMO_SCRIPT.md`, `docs/SCREENSHOT_CHECKLIST.md` + 12 screenshots, `docs/FINAL_REPORT.md`.
- `docker-compose.yml`, `apps/api/Dockerfile` (non-root uid 10001, health check), `apps/web/Dockerfile`; pip/npm network retries added after a registry timeout.
- `.gitignore` hardened (`.env.*` except example, keys/certs, all SQLite side files, logs, coverage, `outputs/official/`); full-history audit found no secrets or organiser files.

## Test commands and results
| Phase | Command | Result |
|---|---|---|
| 1 | `cd apps/api && .venv/Scripts/python -m pytest` | 3 passed |
| 1 | `.venv/Scripts/ruff check app tests services` | clean (after --fix) |
| 1 | `cd apps/web && npx eslint && npx tsc --noEmit && npm run build` | clean; build OK |
| 1 | smoke: uvicorn :8000 + next start :3000, `curl :3000/api/v1/workspace` | 200, proxied JSON |
| 2 | `pytest` | 23 passed (ingest, as-of leakage, upload safety, sanitiser) |
| 2 | `python scripts/ingest.py --source fixture` | 971 docs, 15,500 price rows, 43 post-cutoff docs rejected, evaluator-only files excluded |
| 2 | web `eslint`, `tsc --noEmit` | clean |
| 3 | `pytest` | 53 passed (incl. 6 held-out paraphrased injections, 5 benign texts, burst detection, tamper detection) |
| 4 | `pytest` | 64 passed (council validation/retry/failure/cache via mock provider, runs API, stale recovery, auth) |
| 5 | `pytest` | 73 passed (Brier known values, signal recovery, no spurious skill on noise, purge, leakage tamper test, reproducibility) |
| 6 | `pytest` | 90 passed (cap invariants over random problems, greedy, validator, cash fallback, Sharpe/MDD known values, no-lookahead backtest, de-risking, stress labels, integration) |
| 7 | `pytest` | 102 passed (authorised/forged/unverified/poisoned/hypothetical/arbitrary shocks, baseline immutability, API validation, ledger tamper + no mutation routes, replay reproducibility) |
| 8 | `npx eslint src e2e`, `npx tsc --noEmit`, `npm run build` | clean; build OK (12 routes) |
| 8 | `npx playwright test` (API :8000 + `next start` :3000) | 8 passed: research run, citation drawer, council, poisoned shock rejected, signed shock accepted + comparison, exports + ledger verify/tamper, all screens no client errors, mobile responsive |
| 8 | `pytest` | 103 passed |
| 9 | `python scripts/build_outputs.py --source fixture` (fresh DB) | OK; ledger valid; rate scenario accepted, fraud allegation pending_verification, poisoned rejected, hypothetical labelled; probabilities identical to earlier run (6 dp) |
| 9 | `python scripts/score_outcomes.py` (evaluator-only, synthetic) | Brier 0.25104 vs 0.25 coin flip, n=24 (not meaningful) |
| 9 | `npm run build` + `npx playwright test` (native) | build OK; 8 passed |
| 9 | `docker compose build` | **both images built** (exit 0) after adding pip/npm retries (first attempts failed on Docker Hub TLS timeout / PyPI fetch failure — network, not code) |
| 9 | `docker compose up -d` smoke | API healthy (non-root), web 200, proxy OK; import → run completed, 24 forecasts (SYN-A01 = 0.484129, identical to native), ledger valid |
| 9 | `npx playwright test` against the Docker stack | 8 passed |
| 9 | PowerShell: `scripts\ingest.py --source fixture` from `apps\api` (scratch DB) | exit 0 |
| 9 | final gates (from `apps/api`): `ruff check app services tests ../../scripts` | 1 import-order issue in `scripts/build_outputs.py` (missed earlier because ruff was run from repo root, outside `ruff.toml`) → fixed; now clean |
| 9 | final `pytest` | **103 passed** (6m59s) |
| 9 | final `eslint src e2e playwright.config.ts scripts`, `tsc --noEmit` | clean |
| 4 | live: uvicorn + `POST /api/v1/runs` + poll | completed, 24 companies, 593 verified bundle claims |

| 11 | production `pytest` (local, before push) | **104 passed** (adds the rate-limit isolation test) |
| 11 | `npx playwright test` against https://veridrift-gilt.vercel.app (admin key via env) | **12 passed** (desktop + mobile) |
| 11 | online API checks (auth roles, shock paths, idempotent import, CORS, bundle secret scan) | all as expected; see `docs/DEPLOYMENT_STATUS.md` |

## Next action
Owner (optional): set `ANTHROPIC_API_KEY` on Railway to enable the LLM council (cost estimate in `docs/DEPLOYMENT.md`). When the official dataset is released, upload it with the admin key directly to the Railway API (`docs/DEPLOYMENT.md` → Updating the dataset).
