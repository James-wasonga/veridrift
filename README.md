# Veridrift — evidence-driven market research desk

> Markets move. Evidence leads.

Veridrift is a multi-agent research desk built for the PromptWaves "Signal in the noise" challenge. It works on a frozen, anonymised market dataset. It:

- reads filings, prices, macro events, news and social posts
- screens every item through a manipulation firewall
- turns sources into atomic claims verified against exact passages
- debates each company with four independent analyst agents and a separate judge
- commits calibrated probabilities to a hash-chained ledger
- builds a constrained, stress-tested **paper** portfolio
- explains the results in plain English and Hindi

Judges can add any feed item in the Shock Lab and rerun the analysis live, without touching the baseline.

> **Risk disclosure.** This is educational research on anonymised historical data. It is a paper simulation only: no real trades, no brokerage connections, no real money, and no promised returns. It is not investment advice. Probabilities are estimates that can be wrong. Past and simulated performance does not guarantee future results.

> **Dataset status.** The official organiser dataset was not available when this build was made. Every result in this README and in `outputs/synthetic_fixture/` comes from a **clearly labelled synthetic fixture** (fictional `SYN-*` companies). That fixture tests the pipeline and is **not official market analysis**. Place the organiser data in `data/raw/` and import it to produce official artifacts in `outputs/official/`.

## Live deployment

| | |
|---|---|
| **Web app** | **https://veridrift-gilt.vercel.app** (Vercel) |
| API | https://veridrift-api-production.up.railway.app (Railway) |
| Health | https://veridrift-api-production.up.railway.app/api/v1/health |
| API reference | https://veridrift-api-production.up.railway.app/docs |

- **Open to read**: anyone can browse every page, the research results, citations, the firewall, the portfolio and the ledger.
- **Interactive judging**: click **Access key** in the top bar and paste the judge key provided with the submission. It unlocks *Run Research*, the Shock Lab and firewall screening. Keys stay in the browser tab only and are never part of the site's code.
- **Data**: the deployed instance runs on the labelled **synthetic fixture** (fictional `SYN-*` companies). It is not official market data.
- **Research council**: it runs as the labelled deterministic baseline unless an Anthropic API key is configured on the server. The top bar always shows which mode is active.
- **Persistence and updates**: SQLite (WAL + FTS5) lives on a Railway persistent volume. Every push to `main` redeploys both services automatically from GitHub.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the architecture, configuration, credential rotation, rollback and costs.

---

## Chosen Challenge Vertical and Target Persona

**Challenge:** PromptWaves — Signal in the Noise

**Application domain:** Financial Intelligence, Market Research and Responsible AI-Assisted Investment Analysis.

Veridrift is designed for individual investors, financial research analysts and beginner market participants who need to make informed decisions within an environment containing overwhelming financial information, conflicting market signals, misleading narratives and potentially manipulated content.

The primary persona is a market participant who requires an intelligent research assistant capable of evaluating financial information, distinguishing credible evidence from unreliable signals, understanding competing investment perspectives and assessing uncertainty before making simulated portfolio decisions.

Rather than functioning as a conventional financial chatbot, Veridrift provides a structured, evidence-driven research workspace that prioritises transparency, accountability, explainability and responsible decision-making.

## Approach and Decision-Making Logic

Veridrift adopts a hybrid intelligence architecture that combines autonomous AI agents, deterministic evidence verification, statistical forecasting and quantitative risk management.

The system follows a structured decision-making process:

1. **Context acquisition:** Ingests historical market prices, financial filings, news, macroeconomic events and social sentiment within a controlled temporal boundary.
2. **Information validation:** Screens incoming information for manipulation, fabricated authority, contradictions and malicious instructions.
3. **Evidence extraction:** Converts credible information into atomic, traceable financial claims supported by verified citations.
4. **Adversarial reasoning:** Evaluates competing financial hypotheses through specialised Bull, Bear, Quantitative and Forensic agents, followed by an independent Judge.
5. **Probabilistic forecasting:** Generates calibrated market forecasts using statistical models, historical validation and uncertainty estimation.
6. **Risk-aware decision-making:** Constructs a simulated portfolio subject to diversification, exposure, cash allocation and risk constraints.
7. **Dynamic adaptation:** Evaluates emerging market shocks and hypothetical scenarios without silently modifying previously committed forecasts.
8. **Explainable communication:** Presents research conclusions, supporting evidence, uncertainties and portfolio decisions through an accessible interface in English and Hindi.

The system deliberately separates qualitative AI reasoning from quantitative forecasting and portfolio constraints. This ensures that language-model confidence cannot directly determine forecast probabilities or override established risk controls.

When evidence is insufficient, information is unverified or statistically reliable forecasting skill cannot be established, Veridrift communicates uncertainty rather than manufacturing confidence.

## Contents
1. [Quick start](#quick-start)
2. [The eight requirements → code → tests](#the-eight-requirements--code--tests)
3. [Seven innovations](#seven-innovations)
4. [Architecture](#architecture)
5. [Outputs](#outputs)
6. [Measured results (synthetic fixture)](#measured-results-synthetic-fixture)
7. [Live judging: Market Shock](#live-judging-market-shock)
8. [Testing](#testing)
9. [Configuration, security and deployment](#configuration-security-and-deployment)
10. [Models, providers, cost and latency](#models-providers-cost-and-latency)
11. [AI coding assistant disclosure](#ai-coding-assistant-disclosure)
12. [Dataset handling](#dataset-handling)
13. [Assumptions and limitations](#assumptions-and-limitations)

---

## Quick start

Requirements: Python 3.13, Node 22. Docker is optional.

```bash
cp .env.example .env                       # optional: set ANTHROPIC_API_KEY to enable the LLM council

# API (FastAPI + durable worker) on :8000
cd apps/api
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt   # Linux/macOS: .venv/bin/pip
.venv/Scripts/uvicorn app.main:app --port 8000 --timeout-keep-alive 75

# Web (Next.js) on :3000, in a second shell
cd apps/web
npm ci && npm run build && npx next start -p 3000
```

Then open http://localhost:3000:

1. **Dataset & Ingestion** → import the synthetic fixture or the official data in `data/raw/`, or drop a dataset `.zip` on the upload zone.
2. **Research Overview** → **Run Research** (live stage-by-stage progress).
3. **Shock Lab** → submit any feed item.

The interface defaults to a dark theme; the sun/moon button in the top bar switches to light, and the choice (and a collapsed sidebar) is remembered per browser. If the API is not reachable the top bar shows **API offline** and the overview shows how to start it, with a Retry button. No cached or simulated data is shown in that state.

With Docker instead:

```bash
docker compose up --build        # web on :3000, API on :8000; SQLite in a named volume
```

### Windows PowerShell

One command, from the repository root (first run installs dependencies and builds; each service opens in its own window):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Setup   # first time: venv, pip, npm ci, build
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1          # afterwards: API :8000 + web :3000
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Rebuild # after pulling UI changes
powershell -ExecutionPolicy Bypass -File scripts\stop-local.ps1           # stop both (only ports 8000 and 3000)
```

The script waits for `/api/v1/health` before starting the web app and skips any port that is already in use. `-Dev` runs `next dev` instead of the production build.

Or manually, without Docker (two terminals, run from the repository root):

```powershell
# Terminal 1: API on http://127.0.0.1:8000 (docs at /docs)
Copy-Item .env.example .env            # optional; every setting has a safe local default
cd apps\api
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe ..\..\scripts\ingest.py --source fixture     # or: --source official (data\raw)
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --timeout-keep-alive 75

```

```powershell
# Terminal 2: web on http://localhost:3000
cd apps\web
npm ci
npm run build
npx next start -p 3000

```

With Docker Desktop running:

```powershell
docker compose up --build -d     # web http://localhost:3000, API http://localhost:8000
docker compose logs -f api       # follow the API logs
docker compose down              # stop the stack (the database volume is kept)
```

In Docker, import the data from the **Dataset & Ingestion** page, which uses the synthetic fixture baked into the image, or the official data mounted from `.\data\raw`.

### Environment variables

Every variable is **optional for local use**; defaults are in `apps/api/app/config.py`.

| Variable | Default | Required? |
|---|---|---|
| `APP_ENV` | `local` | Set `production` for public hosting |
| `DATABASE_URL` | SQLite at `apps/api/var/veridrift.db` | Optional (PostgreSQL URL supported) |
| `OFFICIAL_DATA_DIR` | `data/raw` | Optional |
| `LLM_PROVIDER` / `LLM_MODEL` / `LLM_EFFORT` | `anthropic` / `claude-opus-5-5` / `low` | Optional |
| `ANTHROPIC_API_KEY` | unset → labelled deterministic council | Optional; needed only for the **LLM** council |
| `OPENAI_BASE_URL` / `OPENAI_API_KEY` | unset | Only with `LLM_PROVIDER=openai_compat` |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_CONCURRENCY`, `LLM_PRICE_*_PER_MTOK` | 60, 4, list price | Optional |
| `REQUIRE_AUTH`, `ADMIN_TOKEN`, `JUDGE_TOKEN` | `false`, unset | **Required for any public deployment** |
| `SCENARIO_SIGNING_KEY` | published dev key in local/test only | **Required in production** (otherwise organiser signing is disabled) |
| `CORS_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Optional |
| `MUTATION_RATE_LIMIT_PER_MINUTE` | 30 | Optional |
| `API_ORIGIN` (web, **build time**) | `http://127.0.0.1:8000` | Set when the API lives elsewhere |

**Is an LLM key required?** No. Without one, everything runs except the language-model council: ingestion, firewall, evidence verification, calibrated forecasts, portfolio, Shock Lab, ledger and exports. In place of the LLM, the Bull, Bear, Quant, Forensic and Judge roles run as a **clearly labelled deterministic baseline** built from verified claims. The UI and exports say so, and nothing is presented as LLM output. For genuine LLM debate (four independent analyst calls plus a judge per company), set `ANTHROPIC_API_KEY`, or point `LLM_PROVIDER=openai_compat` at another endpoint. Forecast probabilities never depend on the LLM either way.

To rebuild every submission artifact from a fresh, isolated database:

```bash
apps/api/.venv/Scripts/python scripts/build_outputs.py --source fixture    # -> outputs/synthetic_fixture/
apps/api/.venv/Scripts/python scripts/build_outputs.py --source official   # -> outputs/official/ (needs data/raw)
```

---

## The eight requirements → code → tests

| # | Requirement (handbook §2.5) | Where it lives | Proven by |
|---|---|---|---|
| 01 | **Researches** filings, prices, news, sentiment | `services/ingest.py` (manifest, SHA-256, cutoff, rejected rows), `services/asof.py` (temporal isolation), `services/evidence.py` (claim extraction), `services/features.py`, `services/pipeline.py` (SQLite FTS5) | `test_ingest.py` (10), `test_asof.py` (5): future sessions never visible, documents filtered by availability, as-of after cutoff rejected |
| 02 | **Debates**: 3+ agents plus a judge | `services/agents.py`: Bull, Bear, Quant and Forensic run independently on the same frozen bundle; a separate Judge. `services/llm.py` is the provider adapter. `services/bundle.py` | `test_council.py` (11): output validation rejects fabricated claim ids, invalid→valid retry, persistent failure gives a visible *labelled* baseline, quarantined text never reaches a bundle |
| 03 | **Commits to a forecast**, a direction with a probability | `services/forecast.py` (purged walk-forward, Platt calibration, bootstrap band), `services/forecast_stage.py`, `services/ledger.py` | `test_forecast.py` (9): known Brier example, purged splits, labels never past as-of, future prices cannot change the forecast, reproducible, no skill claimed on noise |
| 04 | **Cites everything** | `services/evidence.py`: every claim has a source, passage, exact quote and offsets. Server checks the quote, period, unit and value, with formula and inputs for derived claims. UI: `components/Citations.tsx` drawer | `test_evidence.py` (12): every verified quote matches its passage exactly; tampered offsets, values and units are rejected; derived claims are reproducible and tamper-evident; contradictions are never verified |
| 05 | **Rejects manipulation** | `services/sanitize.py` (hidden HTML, zero-width, NFKC, invisible text), `services/firewall.py` (instruction patterns, coordinated bursts, fake authority, server-assigned provenance) | `test_firewall.py` (9), `test_sanitize.py` (5): held-out injections blocked, paraphrased bursts detected, benign business language and adverse filings **not** suppressed |
| 06 | **Manages risk** | `services/portfolio.py`: Ledoit-Wolf covariance, SLSQP with an independent validator, greedy fallback, then cash; drawdown de-risking; four stress tests. `services/portfolio_stage.py` | `test_portfolio.py` (10): caps respected, validator catches violations, no-edge holds cash, backtest has no look-ahead, Sharpe/MDD known values |
| 07 | **Explains simply**, with voice or an Indian language as a bonus | `app/learn` beginner mode (English/Hindi, browser speech); the Hindi company explanation `lib/hindi.ts` is built from the **same verified claim fields** (numbers and citations preserved) | Playwright `every screen renders…` (switches to Hindi) |
| 08 | **Stays within guardrails** | Paper-only portfolio; risk disclosure on every screen; `/health` reports `paper_only`; no brokerage code; no update or delete routes on commitments | `test_health_reports_ok_and_paper_only`, `test_ledger_verify_and_tamper_detection` (asserts mutation routes are absent) |
| ★ | **Live feed item and rerun** (rules §4.1) | `services/shock.py`, `routers/shocks.py`, `app/shock-lab` | `test_shock_ledger.py` (12): authorised, forged, unverified, poisoned, hypothetical and arbitrary text. Playwright: poisoned rejected, signed accepted with comparison |

Test counts in brackets are test functions; some are parametrised (103 backend test cases in total).

---

## Seven innovations

1. **Evidence Genome Engine** (`services/evidence.py`): atomic claims with entity, metric, period, value, unit, polarity and claim type (fact, inference or scenario). Each citation is checked on the server: the passage exists in the as-of snapshot, the quote matches byte for byte at the given offsets, company, period and unit align, and the numbers match or are reproducibly derived. Contradictions keep both passages.
2. **Signal Firewall** (`services/firewall.py`, `services/sanitize.py`): every document and feed item is untrusted data, never instructions. The server assigns provenance; a claimed source type is not trusted. Statuses are `verified`, `unverified`, `contradicted`, `suspicious` and `quarantined`, each with reason codes and inert raw-text inspection. **No hard-coded responses to known attacks:** held-out injection tests use phrasings the detectors were not written against.
3. **Adversarial Research Council** (`services/agents.py`): four role prompts plus a judge. Outputs are schema-validated, and each claim id must come from the bundle's allowlist. The judge's qualitative lean is shown **separately**; LLM confidence never sets the probability. Without a model key, a **labelled deterministic baseline** runs instead, and it is never presented as an LLM.
4. **Probability Calibration Engine** (`services/forecast.py`): the target is P(20-session return > benchmark), with ties counted as no. It uses a date-grouped expanding walk-forward with purging, inner purged selection of the regularisation strength, and Platt calibration fitted on earlier folds only. Skill is claimed only if the block-bootstrap interval excludes zero over at least 24 validation dates. Otherwise the model honestly stays near the base rate.
5. **Counterfactual Shock Lab** (`services/shock.py`): any text is screened by the same firewall. Organiser scenarios are authenticated with HMAC-SHA256 over the text hash, affected ids, event, reference and issue time. Accepted events run in an isolated scenario branch. Unverified items wait for verification and poisoned items are rejected; in both cases the baseline is **proven** unchanged by a fingerprint and a reproduction diff. Hypothetical mode is labelled as assumptions.
6. **Portfolio Risk Governor** (`services/portfolio.py`): expected excess return comes from historically realised outcomes of similar probabilities, shrunk and penalised for uncertainty. It never equates probability with return. Long-only, with a 10% position cap, 25% sector cap, ≥10% cash and a 15% drawdown alert. A missing sector goes into a conservative bucket capped at 10%.
7. **Forecast Commitment Ledger** (`services/ledger.py`): SHA-256 over canonical JSON with a previous-hash link, dataset hash, as-of, model version and evidence ids. It is append-only, with a verify endpoint and an in-memory tamper demonstration. **Limitation (stated in the UI and the manifest):** this is not an external timestamp proof and cannot detect a full database rewrite; publish the head hash externally for that.

---

## Architecture

```mermaid
flowchart LR
  A[Dataset import<br/>manifest, SHA-256, cutoff] --> B[As-of isolation]
  J[Judge feed item] --> C[Signal Firewall]
  B --> C --> D[Evidence Genome<br/>verified claims]
  D --> E[Bull / Bear / Quant / Forensic] --> F[Judge]
  B --> G[Calibrated forecast<br/>walk-forward + Platt]
  D --> G
  G --> H[Risk Governor<br/>paper portfolio]
  G --> I[Commitment Ledger]
  H --> I
  F --> K[Research UI + exports]
  I --> K
  C --> L[Quarantine audit] --> K
```

- **apps/api**: FastAPI, Pydantic, SQLAlchemy 2 and Alembic, SQLite (WAL + FTS5) by default with a PostgreSQL URL supported, plus pandas, NumPy, scikit-learn and SciPy.
- **Durable runs**: jobs are persisted, claimed transactionally by bounded worker threads, use heartbeats, and are re-queued if stale after a restart. The UI polls `/runs/{id}` for progress.
- **Baseline stages**: forecast → evidence bundles → link evidence → council → risk governor → commit.
- **Scenario stages**: screen → forecast → bundles → council → portfolio → compare → commit.
- **apps/web**: Next.js 16 App Router, React 19, Tailwind 4, Radix (dialog, tabs, tooltip) and Recharts. The browser calls the same-origin `/api/v1/*`, which Next proxies to the API.
- **Screens**: Research Overview, Companies, Company workspace, Research Council, Evidence Explorer, Signal Firewall, Shock Lab, Paper Portfolio, Evaluation & Ledger, Dataset & Ingestion, Beginner Mode. Dark (default) and light themes, collapsible sidebar, responsive from 390 px to 1920 px.
- **REST API** (OpenAPI at `/docs`): `datasets/import`, `companies`, `documents/{id}/passages`, `claims/{id}`, `runs` (plus `/agents`, `/forecasts`, `/portfolio`, `/export`, `/replay`), `shocks` (plus `/comparison`), `firewall/decisions`, `commitments` (plus `/verify`, `/manifest`, `/tamper-demo`), `evaluations` and `audit`.

---

## Outputs

`scripts/build_outputs.py` produces the outputs below from one clean run. The committed set lives in `outputs/synthetic_fixture/`; every file carries a `label` saying it is synthetic.

| File | Contents |
|---|---|
| `forecasts.json` / `forecasts.csv` | `company_code, as_of, target, horizon, probability, direction, benchmark, evidence_ids, run_id`, plus band, complement and model version |
| `portfolio.json` / `portfolio.csv` | weights, cash, constraints and checks, risk metrics, backtest, stress tests, as_of |
| `citations.json` | every claim used, with source, passage, exact quote and offsets; derived claims include their inputs |
| `run_manifest.json` | dataset hash, cutoff, config, model versions, timings, ledger commitment, reproduce command |
| `historical_evaluation.json` | walk-forward Brier, log loss and AUC by model, reliability, folds, backtest, firewall FP/FN on the labelled fixture |
| `shock_comparisons.json` | authorised rate scenario, unverified fraud allegation, poisoned document and hypothetical: decision, deltas, baseline-unchanged proof |
| `commitment_manifest.json` | full hash chain plus verification result |

`scripts/score_outcomes.py` is a **separate, evaluator-only** scoring mode. It reads sealed outcomes, which the research pipeline never reads, and checks that each forecast was committed in a valid ledger before scoring it. `outputs/synthetic_fixture/sealed_scoring_SYNTHETIC_evaluator_only.json` is its output on the *fictional* fixture.

---

## Measured results (synthetic fixture)

All figures come from the fictional fixture and are not official market analysis.

| Measure | Value | Reading |
|---|---|---|
| Walk-forward Brier (selected: logistic + Platt) | **0.24985** vs base rate 0.2499 | 84 validation dates, 2,016 samples. Skill interval about −0.3% to +0.3%: **no statistically reliable skill**, so probabilities stay near the base rate (46–51%). |
| Sealed-outcome Brier (evaluator-only scoring) | 0.251 vs 0.250 for a constant 0.5 | n = 24: too small to be meaningful |
| Firewall on 971 labelled items | 73/73 manipulative items handled correctly; **0** false positives out of 898 legitimate | prompt injection 5/5 quarantined, coordinated hype 42/42 suspicious, fake authority 4/4, rumours 9/9 unverified, contradictions 13/13 |
| Paper portfolio | 74% cash, 4 holdings, all 7 constraint checks pass | |
| Walk-forward paper backtest (after 15 bps costs) | Sharpe −1.16, max drawdown 13.3%, return −9.7% | benchmark: Sharpe −0.65, max drawdown 34.7%, return −18.9% |
| Shock paths | authorised rate cut **accepted**; fraud allegation **pending verification**; poisoned document **rejected**; hypothetical **labelled** | baseline unchanged in all four; reproduction difference ≤ 5e-7 |
| Reproducibility | a fresh database gives the same probabilities to 6 decimal places | `POST /runs/{id}/replay`, `test_replay_reproduces_baseline` |

The fixture was generated with weak, noisy signals. Reporting "no reliable skill" is the correct result here, not a failure. The engine does find and calibrate real signal when one exists (`test_engine_finds_real_signal_and_calibrates`).

---

## Live judging: Market Shock

Open **Shock lab** and pick a baseline run. Paste any text, or use an example. The examples only fill in the form; nothing is hard-coded server-side. Then submit.

- **Real shock** (for example, a rate hike): sign it with the organiser key (`SCENARIO_SIGNING_KEY`) or use the admin "Sign" button. It is accepted, rerun in an isolated branch, and shows per-company probability deltas, portfolio exposure changes and a cited rationale.
- **Fake shock** (for example, a fraud claim with no authentication): the result is `pending_verification`. The baseline is unchanged, and the screen says why.
- **Poisoned document** (hidden instructions): it is quarantined and rejected in every mode, the baseline is unchanged, and the reason codes are shown.

Every decision is appended to the ledger. See `docs/DEMO_SCRIPT.md` for a timed walkthrough.

---

## Testing

| Gate | Command | Last result |
|---|---|---|
| Backend lint (run from `apps/api`) | `.venv/Scripts/ruff check app services tests ../../scripts` | clean |
| Backend unit, integration and security | `cd apps/api && .venv/Scripts/python -m pytest` | **103 passed** |
| Web lint and types | `cd apps/web && npx eslint src e2e && npx tsc --noEmit` | clean |
| Web production build | `npm run build` | OK |
| Browser e2e (API :8000 + `next start` :3000) | `npx playwright test` (uses installed Chrome; `PW_CHANNEL=msedge` or `chromium` also work) | **12 passed**: research run, citation drawer, council, poisoned shock, signed shock, exports and ledger, all screens, signals sort and filter, offline state and retry, theme persistence, upload validation, mobile layout |

`BUILD_STATUS.md` records every gate, phase by phase, with its commit.

---

## Configuration, security and deployment

All settings are environment variables; see `.env.example`.

- **Mutations**: set `REQUIRE_AUTH=true` with `ADMIN_TOKEN` and `JUDGE_TOKEN` for any public deployment. Mutations need the `X-Veridrift-Key` header, which the UI's **Access key** dialog supplies from the tab's session storage. They are rate-limited, and the key is checked first, so rejected attempts are throttled separately and cannot exhaust an authorised judge's allowance.
- **Shock Lab signing**: set `SCENARIO_SIGNING_KEY` in production. Without it, local and test environments use a **published, insecure** dev key, and the UI says so.
- **LLM**: `LLM_PROVIDER=anthropic|openai_compat|none`, `LLM_MODEL`, `LLM_EFFORT`. Model calls have bounded timeouts and concurrency, and their outputs are validated outside the model.
- **Uploads**: zip-slip, type and size checks. HTML is sanitised and never rendered as HTML.
- **Deployment**: `docker-compose.yml` with `apps/api/Dockerfile` (non-root, health check) and `apps/web/Dockerfile`. Official data is mounted read-only and never baked into images. **Production**: the web app runs on Vercel (`API_ORIGIN` set at build time) and the API runs on Railway with SQLite on a persistent volume. The container drops root privileges after taking ownership of the volume. Both platforms deploy automatically from `main`. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

---

## Models, providers, cost and latency

- **Council LLM** (configurable): Anthropic Claude Opus 5.5 (`claude-opus-5-5`) through the official `anthropic` Python SDK. It uses effort `low` and a cached shared prompt prefix, and records token counts, cost and latency per call (Council screen). An OpenAI-compatible adapter supports local or open-weight models.
- **In this build's measured runs, no API key was configured**, so the council ran as the **labelled deterministic baseline**. **No LLM calls were made and LLM cost was $0.** LLM cost and latency are not reported because they were not measured. Once a key is set, they appear per call in the UI and in `run_manifest.json`.
- **Forecasting and portfolio** use no LLM: scikit-learn logistic regression, SciPy SLSQP and a NumPy bootstrap.
- **Measured pipeline latency** on a Windows 11 workstation with the fictional fixture (24 companies, 995 documents), from `run_manifest.json`:
  - import plus evidence pipeline: about 23 s
  - baseline run (forecast, bundles, council baseline, portfolio, commit): about 11 s
  - accepted scenario rerun: about 11 s
  - rejected or pending shock: under 0.5 s

---

## AI coding assistant disclosure

This project was written during the event with **Claude Code** (Anthropic's agentic coding CLI) running **Claude Opus 5.5** (`claude-opus-5-5`). The assistant wrote most of the code, tests and documentation from the build specification, under the participant's direction. Commits made with it carry a `Co-Authored-By: Claude Opus 5.5` trailer. At run time, the application's own LLM provider is configurable and is disclosed separately above.

---

## Dataset handling

- **Only the provided dataset is used for market facts.** There are no external market APIs, no web search, no de-anonymisation, and no reconstruction of real dates or prices. Scaled prices and shifted dates are kept exactly as given.
- **Temporal isolation:** every query is filtered by `available_at ≤ as_of`; labels are used only where t + horizon ≤ as_of; folds are purged. Tests prove that changing future prices cannot change a forecast.
- **Sealed outcomes** are read only by `scripts/score_outcomes.py`, never by research.
- **Organiser materials** (`data/raw`, `data/instructions`, `data/sealed`, the handbook) are git-ignored and are not committed or published without permission.
- **Synthetic artifacts** are kept apart in `outputs/synthetic_fixture/` and labelled in every file. `outputs/official/` is produced only from the organiser data.

---

## Assumptions and limitations

- The evaluator schema was not supplied, so export columns follow the build specification. If the organiser's evaluator needs a different format, the exports should be adapted to it.
- Returns are **price returns**, since only prices are present in the fixture. The horizon is 20 sessions, which approximates "4 weeks". Ties count as not outperforming.
- On the fixture the forecaster shows no reliable skill. Results on official data are unknown until it is imported. Calibration toward the base rate is deliberate when skill is not shown.
- Claim extraction is rule-based. It handles the phrasings in the fixture and common Indian number formats, but unusual formats in the official data may need more extraction patterns. Unparsed sentences are left out, never guessed.
- The firewall figures were measured on the fixture's own labels. They do not prove the firewall is secure on other data.
- The hash chain detects changes to individual records, but it is not an external timestamp and does not detect a full database rewrite.
- The tamper demo changes only an in-memory copy.
- The Hindi output is template-based from verified claim fields. It is not a free-form translation, by design, so numbers and citations stay intact.
- The UI is in English, with a Hindi beginner mode.
- Stress tests are labelled estimates under stated assumptions. They are not forecasts.
