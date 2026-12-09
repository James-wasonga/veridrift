# Veridrift — BUILD_STATUS

_Last updated: 2026-12-09 (session 1)_

## Current state
- **Current branch:** main → next `feat/02-frozen-market`
- **Last successful commit:** b86ad40 (merge feat/01-foundation)
- **Phase:** 1 complete

## Environment inspection (actual)
| Item | Finding |
|---|---|
| OS | Windows 11 Pro, Git Bash + PowerShell |
| Python | 3.13.7 (system); project venv at `apps/api/.venv` |
| Node / npm / pnpm | 22.19.0 / 11.0.0 / available |
| Docker | 29.6.1 installed (not required for local run) |
| Official dataset | **NOT PROVIDED** — `data/raw/` and `data/instructions/` are empty |
| Evaluator schema | **NOT PROVIDED** |
| LLM credentials | **NONE** — `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` unset; no local Ollama/LM Studio |
| Handbook | Read in full (8 pages). Not committed (organizer material, `.gitignore`d) |

## Blockers (external)
1. Official frozen dataset not present → ingestion is schema-adaptive; all results produced so far use the **clearly labelled synthetic fixture** (`namespace=synthetic`). No synthetic number is official.
2. No LLM API key → agent council runs real provider code when a key is configured; otherwise a **labelled deterministic baseline** is produced and the run is marked `agents_mode=deterministic_baseline` (never presented as LLM multi-agent completion).
3. Evaluator output schema unknown → exports follow spec §9; adapter point in `apps/api/services/export.py`.
4. Deployment / submission require user authorisation — not performed.

## Implementation plan (branches, in order)
| # | Branch | Deliverable / gate | Status |
|---|---|---|---|
| 1 | feat/01-foundation | Monorepo scaffold, FastAPI + SQLAlchemy/Alembic, env, health, Next.js UI shell | **done** (7112745, merge b86ad40) |
| 2 | feat/02-frozen-market | Schema-adaptive ingestion, manifest (SHA-256), as-of guard, synthetic fixture, leakage tests | pending |
| 3 | feat/03-evidence-firewall | Passages, claims, citation verification, contradiction, firewall + quarantine, attack tests | pending |
| 4 | feat/04-research-council | Bull/Bear/Quant/Forensic + Judge, provider adapter, validation, retries, cache, job worker | pending |
| 5 | feat/05-calibrated-forecast | Features, purged walk-forward, calibration, Brier, bootstrap uncertainty, exports | pending |
| 6 | feat/06-risk-governor | Constrained optimiser, validation, backtest Sharpe/MDD, stress tests | pending |
| 7 | feat/07-shock-ledger | Shock Lab (live judge input), scenario branch, comparisons, hash-chain ledger | pending |
| 8 | feat/08-product-experience | All screens, citation drawer, beginner mode + Hindi, accessibility, browser tests | pending |
| 9 | feat/09-release | Integration, outputs/, README, demo script, deployment config, build + smoke | pending |

## Completed features
### Phase 1 — foundation (feat/01-foundation, 7112745 → merge b86ad40)
- `apps/api`: FastAPI factory (`app/main.py`), settings (`app/config.py`), SQLAlchemy models for all spec §6 tables + audit/cache (`app/models.py`), Alembic (`migrations/`, auto-upgrade on startup), role auth + rate limiting (`app/security.py`), `/api/v1/health`, `/api/v1/workspace`.
- `apps/web`: Next.js 16.5 / React 19 / Tailwind 4; shell (`src/components/AppShell.tsx`), UI primitives (`src/components/ui`), typed client + `/api/v1` proxy (`next.config.ts`).
- `.env.example`, `.gitignore` (organizer data and handbook excluded).

## Test commands and results
| Phase | Command | Result |
|---|---|---|
| 1 | `cd apps/api && .venv/Scripts/python -m pytest` | 3 passed |
| 1 | `.venv/Scripts/ruff check app tests services` | clean (after --fix) |
| 1 | `cd apps/web && npx eslint && npx tsc --noEmit && npm run build` | clean; build OK |
| 1 | smoke: uvicorn :8000 + next start :3000, `curl :3000/api/v1/workspace` | 200, proxied JSON |

## Next action
Create `feat/02-frozen-market`: synthetic fixture generator, schema-adaptive ingestion, manifest, as-of guard, leakage tests.
