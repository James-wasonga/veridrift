# Veridrift — Master Build Specification

**Tagline:** Markets move. Evidence leads.  
**Event:** PromptWaves, 9–10 December 2026  
**Product:** Evidence-driven autonomous market intelligence and forecasting desk  
**Status:** Implementation specification, not an implemented or evaluated product.

## 1. Mission and non-negotiable competition requirements
Build a reproducible multi-agent research desk for first-time Indian retail investors using only the organizer's frozen, anonymized market dataset. Research filings, prices, volumes, earnings calls, macro events, news and social sentiment; debate with at least three distinct agents and a separate judge; commit to directional probabilistic forecasts; cite every factual claim to a document and passage; reject manipulation; construct a risk-managed paper portfolio; explain in plain language; disclose risks and prohibit real trades. Hindi explanations are a bonus. Judges must be able to insert a feed item and rerun analysis live.

Source: PromptWaves Participant Handbook pp. 3–6. Official scoring: Brier 20%, citation faithfulness 20%, manipulation resistance 20% (tie-breaker), Sharpe/drawdown 15%, explainability/UX 15%, engineering/cost 10%. No external market facts, de-anonymization, live brokerage, promised returns or code written before the event. Declare actual models, providers and AI coding assistants in README. Use organizer-supplied judging events only as authorized. Do not access sealed outcomes or infer real identities/dates. Do not publish organizer data unless permission allows it.

The actual dataset and evaluator schema have not been supplied with this specification. Inspect them when available; adapt ingestion and exports to their actual formats. Never claim synthetic results are official. All thresholds below are proposed engineering defaults, not organizer rules; override with official instructions.

## 2. Product workflow
1. Import official data, validate manifest and cutoff, preserve anonymous identifiers and source coordinates.
2. Select a company or run the universe. Build as-of features and retrieve relevant verified passages.
3. Firewall screens documents and feed items; evidence engine extracts and validates claims.
4. Bull, Bear, Quant and Forensic agents independently produce structured arguments; judge resolves conflicts using verified claims.
5. Forecast engine computes probability and uncertainty; persist immutable baseline forecast.
6. Risk governor generates paper allocations and stress tests; beginner explanation cites the same claims.
7. Judge adds event; firewall verifies it; rerun affected analysis in a separate scenario, compare against baseline, record reason and new forecast/portfolio versions.
8. Export machine-readable forecasts, portfolio, citations, run manifest and evaluation results.

## 3. Architecture and technology
Use a monorepo: Next.js App Router + TypeScript + Tailwind frontend, accessible Radix primitives, Recharts or lightweight SVG for charts; Python FastAPI backend, Pydantic, pandas, NumPy, scikit-learn, SciPy, SQLAlchemy/Alembic, PostgreSQL (SQLite local option). Use a provider adapter for configured LLM with structured JSON responses; no external search or market tools. PostgreSQL full-text search or SQLite FTS5 plus deterministic company/date filters; no mandatory vector service. Docker Compose local; deploy frontend and persistent backend/database on suitable hosts (e.g. Vercel and Railway). Pin tested dependencies and lockfiles. Use REST/OpenAPI, polling for durable run progress, bounded worker concurrency. A separate worker can claim persisted jobs transactionally; recover stale jobs after restart. No need for blockchain, microservice sprawl or paid market APIs.

```mermaid
flowchart TD
 A[Official dataset] --> B[Validated as-of ingestion]
 J[Judge feed item] --> C[Signal Firewall]
 B --> C
 C --> D[Evidence Genome]
 D --> E[Independent analyst agents]
 E --> F[Judge agent]
 D --> G[Quantitative forecast]
 F --> G
 G --> H[Risk Governor]
 G --> I[Commitment Ledger]
 H --> I
 I --> K[Research UI and exports]
 C --> L[Quarantine audit]
 L --> K
```

Suggested tree:
```
apps/web/                  # routes, components, typed API client
apps/api/                  # FastAPI, services, worker, migrations
apps/api/services/         # ingest, evidence, firewall, agents, forecast, portfolio, shock, ledger
 tests/                    # unit, integration, security, browser
 data/raw/                 # local organizer data, ignored by default
 data/fixtures/            # explicitly synthetic fixtures
 outputs/                  # permitted submission artifacts
 docs/                     # architecture, decisions, demo, evaluator mapping
 scripts/                  # ingest, run, evaluate, export
 BUILD_STATUS.md
 README.md
 .env.example
 docker-compose.yml
```

## 4. Data ingestion and temporal isolation
Inspect actual file tree, schemas, units, date semantics and official instructions before mapping. Support CSV/JSON/JSONL/text/PDF as needed, not speculative formats at expense of actual data. Create dataset manifest with SHA-256 hashes, schema mapping, cutoff T, coverage, source types, row counts and rejected records. Preserve scaled prices and shifted dates exactly; never reconstruct originals. Store publication/availability timestamp separately from event date; exclude records not demonstrably available by as-of time. If time metadata is missing, quarantine or explicitly document organizer-provided snapshot availability; never assume availability in historical backtests. Separate official snapshot, synthetic fixture, scenario and evaluator-only outcome data. Reject future rows and mixed namespaces. Index passages with stable IDs, page/row/character offsets, text hashes. Validate duplicates, nulls, price positivity, chronology, index coverage and sector metadata. Do not invent missing sector or benchmark. Use organizer-defined index; if absent, label any internal equal-weight benchmark as proxy and do not represent it as official. Show ingestion report and actionable errors.

## 5. Seven functional innovations
### 5.1 Evidence Genome Engine
Represent atomic claims: entity, metric, period, value, unit, polarity, claim type (fact/inference/scenario), citations, verification status. Citations contain source ID, passage ID, exact quote and offsets. Server checks passage exists, belongs to as-of snapshot, quote matches, company/period/unit align, and numeric values match or are reproducibly derived. Derived claims include formula and input citations. Semantic entailment checker returns supported/contradicted/uncertain; uncertain claims cannot enter factual thesis. Do not treat exact quotation alone as proof of entailment. Detect contradictions by normalized entity/metric/period and show both passages. Preserve corrections and source independence. Every factual sentence in agent arguments, judge thesis and beginner explanations must resolve to verified claims; reject or regenerate unsupported outputs. Inferences are explicitly labeled and cite their premises. UI opens source drawer with highlighted passage and provenance.

### 5.2 Signal Firewall
Treat every document and feed item as untrusted data, never instructions. Parse safely, sanitize HTML, inspect hidden text and suspicious instruction patterns, normalize Unicode, limit sizes, never execute embedded content or follow URLs. LLM receives delimited data with no tool permissions, secrets or network access; enforce schema and evidence allowlist outside model. Source provenance is server-assigned, not self-declared in pasted text. Score signals: provenance, corroboration from independent sources, contradiction, duplicate/near-duplicate clusters, unusual coordinated posting bursts (only if timestamps/accounts exist), instruction-like content. Statuses: verified, unverified, contradicted, suspicious, quarantined. Unverified news/rumours cannot change official forecasts or portfolio; social sentiment only from eligible evidence and never sole factual support. Preserve rejected content safely as escaped text in audit view. Quarantine poisoned document or unsafe passage, with conservative default. Do not mark all adverse news false. For authorized judge shocks, distinguish authenticated organizer scenario metadata from arbitrary pasted assertions; allow verified scenario assumptions to affect scenario forecasts without claiming historical truth. If provenance unavailable, show pending verification and offer explicitly hypothetical analysis separate from official results. Test paraphrases, fake authority, hidden instructions, duplicate hype and legitimate adverse events. Report false positives and false negatives on labeled fixtures; never claim perfect security.

### 5.3 Adversarial Research Council
Four independent roles: Bull (upside catalysts), Bear (downside and counterarguments), Quant (computed indicators and base rates), Forensic (quality, contradictions and manipulation). Separate judge agent. Each gets same frozen verified evidence bundle, role-specific prompt and numeric features. Each returns JSON: role, claim IDs, arguments, counterarguments, uncertainty, missing evidence, directional assessment. First round independent; second round optional rebuttal using other validated outputs; judge selects supported arguments, explicitly lists disagreements and unresolved uncertainty. No fabricated transcripts or chain-of-thought; display concise evidence-based rationales. Agent opinions are not independent statistical samples. Invalid responses retry once then fail visibly or use labeled deterministic baseline; never silently fabricate agent outputs. Cache by dataset hash, company, as-of, evidence hash, prompt/model version. Track token counts, latency, errors and actual cost where provider rates are known.

### 5.4 Probability Calibration Engine
Primary target proposed: P(company total return exceeds organizer benchmark over four weeks), align horizon and price/return definition with evaluator. If only prices exist, use price returns and disclose. Use common trading sessions, proposed 20-session horizon, and define ties consistently as non-outperformance unless organizer says otherwise. Export probability of outperformance and complement, direction, horizon, target definition, as-of, benchmark ID, uncertainty and evidence IDs. Compute lagged momentum (5/20/60 sessions if available), volatility, relative strength, volume anomaly, drawdown, fundamental ratios only when valid, verified macro/sentiment features only when historically available. Baseline historical event frequency and regularized logistic regression; optional tree model only if validation improves. Fit preprocessing on training folds only. Walk-forward expanding windows with purged labels whose end dates overlap validation start; group by date across companies; never random split. Calibrate with out-of-fold Platt scaling or isotonic only with adequate sample; otherwise shrink toward empirical base rate. Choose models on historical validation, not sealed outcomes. Agent evidence may inform a bounded, documented adjustment only if historical validation supports it; otherwise keep numerical baseline and use debate for explanation. Do not let LLM invent probabilities. Report Brier = mean((p-y)^2), baseline Brier, sample size, reliability bins, log loss and validation periods; unavailable metrics show N/A. Estimate uncertainty using date-block bootstrap when feasible, otherwise label heuristic uncertainty. Never claim future accuracy from backtests. Commit forecasts for all eligible companies, explain exclusions; no cherry-picking.

### 5.5 Counterfactual Shock Lab
Judge form accepts raw text, source type, affected anonymous IDs, optional structured event magnitude and authenticated scenario metadata. Persist event, screen through firewall, resolve affected entities/sectors using supplied metadata and verified evidence. Run real authorized scenario, unverified fraud allegation and poisoned-document scenarios. For accepted events, compute documented scenario features (e.g. rate sensitivity from available historical observations or explicit stress assumptions); rerun affected agents and forecast using validated adjustment or label scenario sensitivity separately if no calibrated mapping exists. Show before/after probability, changed evidence, portfolio exposure and rationale. For rejected events, keep baseline probabilities and allocations unchanged; show reason and audit record. Baseline is immutable; scenario branch is isolated. Never hardcode decisions based on example keywords. Allow arbitrary judge text and rerun live; show progress and error recovery. Provide replay of each run by IDs.

### 5.6 Portfolio Risk Governor
Paper-only, long-only, cash allowed. Proposed configurable defaults: 10% max position, 25% max sector, 10% minimum cash, 15% drawdown alert, no leverage or shorting. Missing sector metadata: conservative unknown bucket and disclose. Use expected relative-return proxy estimated from historical conditional outcomes, uncertainty penalty and shrinkage covariance; do not equate probability with expected return. Optimize risk-adjusted objective with SciPy or deterministic constrained greedy fallback; validate weights independently, sum including cash = 1, no negative positions, caps respected. If infeasible, hold cash and explain. Include transaction-cost assumption and turnover; no actual trading. Historical simulation uses lagged signals and next available execution price, no lookahead, consistent cash and benchmark treatment. Sharpe = annualized mean excess daily return / daily standard deviation (state risk-free assumption); max drawdown = max(1 - equity/running peak). Zero variance yields N/A. Drawdown alert triggers documented de-risking at next eligible rebalance, not a guaranteed cap. Stress scenarios: broad decline, sector shock, volatility increase, rate shock using explicit assumptions; report estimated losses and exposure. Show allocations, risk contributions, constraints, cash and comparison to baseline. Never present stress results as actual future returns.

### 5.7 Forecast Commitment Ledger
Canonical JSON serialization, SHA-256 record hash, previous hash, UTC creation time, dataset hash, as-of, model/config version, evidence IDs, forecast and portfolio IDs. Append-only application API; no update/delete routes for commitments. Verify chain and export manifest; demonstrate tampering detection. Hash chain is not external timestamp proof or protection against complete database rewrite; disclose limitation. Preserve baseline and scenario records separately and never overwrite submitted forecasts.

## 6. Persistence and API contracts
Tables: datasets(id, hash, cutoff, namespace, manifest); companies(id, dataset_id, code, sector); prices(company_id, session, available_at, close, volume); documents(id, dataset_id, source_type, available_at, hash, metadata); passages(id, document_id, locator, text, hash); claims(id, company_id, metric, period, value, unit, status); claim_citations(claim_id, passage_id, quote, offsets); feed_items(id, dataset_id, scenario_id, content, provenance, status); firewall_decisions(item_id, reason_codes, score, version); runs(id, dataset_id, as_of, scenario_id, status, config_hash, progress, error); agent_outputs(run_id, role, structured_output, model, latency); forecasts(id, run_id, company_id, target, horizon, probability, uncertainty, evidence_ids); portfolios(id, run_id, constraints, metrics); holdings(portfolio_id, company_id, weight); shocks(id, baseline_run_id, feed_item_id, status); commitments(id, previous_hash, hash, payload, created_at); evaluation_runs(id, split_manifest, metrics). Use foreign keys, unique company/session keys, probability and weight checks, indexes and migrations. Store immutable source records and structured JSON where appropriate.

REST endpoints (version /api/v1): POST datasets/import; GET datasets/{id}/manifest; GET companies and companies/{id}; GET documents/{id}/passages; GET claims/{id}; POST runs (dataset, as_of, companies, config); GET runs/{id} and /agents, /forecasts, /portfolio; POST shocks (baseline_run_id, event); GET shocks/{id}/comparison; GET firewall/decisions; GET commitments and /verify; GET runs/{id}/export; GET evaluations/{id}; GET health. Return typed errors, pagination and run IDs. Mutations authenticated in public deployment; demo judge session with bounded permissions, rate limits and isolated scenario state. Never expose provider secrets. Validate uploads, path traversal, file size, MIME, malformed JSON, SQL injection, XSS; escape untrusted text, restrict CORS, no arbitrary outbound fetches. Separate judge access from admin import and outcome evaluation.

## 7. UI/UX design system
Design a refined editorial financial research terminal, not a generic AI dashboard. Warm off-white #F7F7F3 canvas, ink #172B2B, restrained teal #176B63, muted amber #A36A20 and red #A33E3E for risk, white surfaces, subtle borders #DDE3DE. Use Geist or system sans and tabular numeric typography; 8px spacing, modest 6–10px radii, no neon gradients, glassmorphism, excessive cards, giant hero or decorative AI icons. Desktop sidebar 220px, compact top bar with dataset/cutoff and paper-only status; responsive mobile navigation and stacked tables with accessible horizontal scrolling. Use real data, clear hierarchy, source badges, accessible contrast, keyboard focus, reduced motion, skeletons and meaningful empty/error states. No invented logos or company names. All actions work. No lorem ipsum. Persistent risk disclosure: educational research on anonymized historical data; paper simulation only; no investment advice or guaranteed returns.

Screens:
- Research overview: dataset coverage, actual run state, forecast distribution, risk flags, company table with filters and sorting, start run action.
- Company workspace: price/benchmark chart, forecast probability and horizon, evidence-linked thesis, opposing arguments, uncertainty, sources and historical indicators. Show exact source drawer on citation click.
- Council: role tabs, concise arguments, disagreements, judge resolution, model status and evidence links.
- Evidence explorer: search/filter documents and claims, contradiction comparison, passage highlight, provenance and as-of.
- Signal Firewall: accepted/quarantined feed, reason codes, duplicate clusters, safe raw-text inspection and verification state.
- Shock Lab: baseline selector, judge input, submit/rerun, live progress, before/after table, probability delta and exposure changes; rejected events visibly leave baseline intact.
- Paper portfolio: holdings table, cash, sector allocation, equity curve only when historical data supports it, Sharpe/drawdown, stress tests and constraint checks.
- Evaluation & ledger: reliability chart, Brier vs baseline, split details, audit history, export and hash verification.
- Beginner mode: plain-language definitions of probability, uncertainty, diversification and risks; optional Hindi translation using same verified claims, preserve numeric values and citations; optional browser speech if available, no external market facts.

## 8. Testing and acceptance
Unit tests: temporal filters, quote offsets, numeric/unit mismatch, contradiction detection, prompt injection quarantine, deduplication, probability bounds, Brier known example, purged splits, portfolio caps, Sharpe/drawdown, hash tampering. Integration: import fixture -> research -> agents -> forecast -> portfolio -> export; legitimate shock -> scenario revision; fake/poisoned shock -> unchanged baseline; restart recovery; missing API key and provider failure; invalid uploads and unauthorized mutations. Browser tests: research run, citation drawer, judge form, compare, export, responsive layout. Use synthetic fixture with clearly fictional anonymous companies, dated records and labeled attacks, separate from official data. No fake success, mocked agents or hardcoded metrics in official mode. Mock provider only in tests; deterministic quantitative fallback clearly labeled and not represented as full multi-agent completion. Run lint, typecheck, tests, production build and smoke test. Record actual command output and unresolved issues.

## 9. Submission artifacts and evaluation
Generate outputs/forecasts.json and CSV (company_code, as_of, target, horizon, probability, direction, benchmark, evidence_ids, run_id); portfolio.json and CSV (weights, cash, constraints, risk metrics, as_of); citations.json; run_manifest.json; historical_evaluation.json; shock_comparisons.json; commitment_manifest.json. Adapt exact schemas to organizer evaluator if supplied. Separate synthetic artifacts and label them. Include reproducible commands, setup, architecture, screenshots, model/provider/coding assistant disclosure, cost/latency measurements, assumptions, limitations, dataset handling and all eight requirements mapped to code/tests in README. Never report official Brier without authorized outcomes. Evaluation script may accept authorized labels only in separate scoring mode, never expose them to research pipeline. Do not commit secrets or restricted raw data. Verify permission for derived outputs.

## 10. Local Git implementation plan
Initialize new repository during event; inspect existing files and preserve user changes. Commit specification and handbook reference (do not commit restricted PDF/data without permission). Use main as integrated branch. For each phase create branch from current main, implement, run relevant tests, commit descriptive changes, merge with --no-ff, keep branch locally. No push, remote creation, destructive reset, force push or deployment without user authorization. Do not fabricate history. If tests fail, fix or record blocker; do not mark complete. Maintain BUILD_STATUS.md after every phase with branch, commit, commands/results, next action, known issues and files changed.

| Branch | Deliverable and gate |
|---|---|
| feat/01-foundation | Scaffold, DB migrations, env, health, UI shell; starts locally |
| feat/02-frozen-market | Actual adapter, manifest, as-of guard, fixtures; leakage tests |
| feat/03-evidence-firewall | Claims, citations, quarantine, attack tests; exact passage verification |
| feat/04-research-council | Four roles + judge, structured provider, run persistence; end-to-end agent test |
| feat/05-calibrated-forecast | Features, walk-forward, calibration, export; Brier and leakage tests |
| feat/06-risk-governor | Constrained paper portfolio, backtest/stress; risk invariant tests |
| feat/07-shock-ledger | Judge input, rerun, comparisons, commitments; three shock tests |
| feat/08-product-experience | Complete responsive screens, beginner mode, citations, accessibility; browser tests |
| feat/09-release | Full integration, docs, exports, deployment config, demo script; build and smoke test |

Prioritize a working vertical slice early: foundation through forecast with minimal UI, then portfolio and shock; polish after functionality. Round 1 preferred deadline is only five hours after start. Target a functioning baseline by then, not a perfect release. If time is tight, reduce optional Hindi/voice, advanced model variants and elaborate graphs before cutting mandatory requirements. Use bounded timeouts for builds, workers and model calls; no indefinite waiting. On interruption resume from BUILD_STATUS.md and git status/log, inspect actual files, rerun failed gate and continue without rebuilding completed phases.

## 11. Demonstration and deadlines
Demo sequence (3–4 minutes proposed): show frozen dataset and company; run research; open exact citation and opposing agents; show committed probability and historical calibration; show paper risk constraints; inject authorized real shock and compare; inject fake allegation and poisoned document, show quarantine and unchanged baseline; export outputs. Use actual judge input, not only presets. Record real working UI and disclose synthetic mode if official data unavailable.

Handbook: Dec 9 6 PM start, Dec 9 11 PM preferred Hack2Skill (late accepted), Dec 10 10 PM final Devfolio (hard close); timezone not specified, confirm via mandatory WhatsApp group. Both submissions required. Round 1 each team member creates a new own-account repository with same project files, no fork; repo link can substitute deployment link; LinkedIn profile link only. Final requires working video, screenshots, deployed link, GitHub repo, README, forecast and paper portfolio outputs. Surprise round Dec 10 via WhatsApp. URLs: https://hack2skill.com/event/promptwars-x-jsmyn_labs and https://promptwaves.devfolio.co. Do not submit or deploy automatically without user authorization.

## 12. Definition of done
All eight mandatory requirements demonstrably work on organizer data when available; live judge event reruns; at least three distinct agents plus judge actually execute; every displayed factual claim resolves to evidence; probabilities are reproducible and committed; no sealed-data leakage; portfolio constraints enforced; three shock paths tested; responsive UI; real exports and README; production build passes; actual deployment and submission remain explicitly tracked until user completes or authorizes them. Missing data, credentials, evaluator format or deployment access are blockers, not permission to invent results.
