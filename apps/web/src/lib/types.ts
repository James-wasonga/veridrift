// Response shapes returned by the FastAPI service (apps/api/app/routers).

export type Health = {
  status: string;
  environment: string;
  datasets: number;
  llm: { provider: string; model: string; configured: boolean };
  auth_required: boolean;
  scenario_signing?: string;
  disclosure: string;
};

export type DatasetSummary = {
  id: string;
  name: string;
  namespace: "official" | "synthetic";
  hash: string;
  cutoff: string;
  created_at: string;
  status: string;
  counts: Record<string, number>;
};

export type RunSummary = {
  id: string;
  kind: "baseline" | "scenario" | "hypothetical";
  status: "queued" | "running" | "completed" | "failed";
  stage: string;
  progress: number;
  as_of: string;
  agents_mode: string | null;
  error: string | null;
  created_at: string;
  finished_at: string | null;
  parent_run_id: string | null;
  scenario_id: string | null;
  companies: string[];
  summary: Record<string, unknown>;
};

export type Workspace = {
  health: Health;
  dataset: DatasetSummary | null;
  latest_run: RunSummary | null;
  latest_completed_run: RunSummary | null;
};

export type Point = { text: string; claim_ids: string[]; kind: "fact" | "inference" };

export type Forecast = {
  id: string;
  run_id: string;
  company_code: string;
  sector: string;
  as_of: string;
  target: string;
  horizon: number;
  status: "committed" | "excluded";
  probability: number | null;
  probability_complement: number | null;
  probability_model_raw: number | null;
  uncertainty: number | null;
  ci_low: number | null;
  ci_high: number | null;
  uncertainty_method: string | null;
  direction: string | null;
  benchmark: string;
  evidence_ids: string[];
  features: Record<string, number | null>;
  model_version: string;
  exclusion_reason: string | null;
  scenario_note: Record<string, unknown>;
};

export type ForecastList = { run_id: string; as_of: string; kind: string; items: Forecast[]; evaluation_id: string | null };

export type AgentOutput = {
  id: number;
  company_code: string;
  role: "bull" | "bear" | "quant" | "forensic" | "judge";
  round: number;
  mode: "llm" | "deterministic_baseline" | "failed";
  valid: boolean;
  output: {
    stance?: string;
    summary?: string;
    arguments?: Point[];
    counterarguments?: Point[];
    uncertainties?: string[];
    missing_evidence?: string[];
    direction?: string;
    thesis?: Point[];
    accepted?: { role: string; index: number }[];
    rejected?: { role: string; index: number; reason?: string }[];
    disagreements?: { topic: string; roles: string[]; resolution: string }[];
    unresolved_uncertainties?: string[];
    beginner_explanation?: Point[];
  } | null;
  validation_errors: string[];
  provider: string | null;
  model: string | null;
  latency_ms: number | null;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number | null;
  cache_hit: boolean;
  attempts: number;
};

export type Citation = {
  passage_id: string;
  quote: string;
  char_start: number;
  char_end: number;
  verified: boolean;
  checks: Record<string, boolean>;
  entailment: string;
  passage_text: string;
  locator: string;
  passage_hash: string;
  document: { id: string; title: string; source_type: string; source_name: string; available_at: string | null; firewall_status: string; provenance_tier: string; origin_file: string | null };
};

export type Claim = {
  id: string;
  company_code: string | null;
  scope: string;
  metric: string;
  period: string | null;
  value: number | null;
  unit: string | null;
  polarity: string;
  claim_type: string;
  statement: string;
  status: string;
  entailment: string;
  available_at: string | null;
  formula: string | null;
  input_claim_ids: string[];
  hedged: boolean;
  document_id: string | null;
  source_type: string | null;
  corroborated_by: string[] | null;
  contradicted_by: string[] | null;
  citations?: Citation[];
  inputs?: Claim[];
  contradictions?: { other_claim: Claim | null; resolution: string }[];
};

export type Holding = { company_code: string; weight: number; sector: string; expected_excess: number | null; risk_contribution: number | null };

export type Check = { ok: boolean; value: number; limit: number; by_sector?: Record<string, { weight: number; cap: number; ok: boolean }> };

export type Backtest = {
  available: boolean;
  start: string;
  end: string;
  sessions: number;
  rebalances: number;
  execution: string;
  signal_source: string;
  transaction_cost_bps: number;
  risk_free_assumption_annual: number;
  portfolio: { total_return: number; annualised_return: number | null; annualised_volatility: number | null; sharpe: number | null; max_drawdown: number; average_cash: number; turnover_total: number };
  benchmark: { total_return: number; sharpe: number | null; max_drawdown: number; note: string };
  drawdown_events: { session: string; drawdown: number; action: string }[];
  equity_curve: { session: string; portfolio: number; benchmark: number }[];
  note: string;
};

export type StressTest = { name: string; assumption: string; estimated_portfolio_return: number; exposure: number; label: string };

export type PortfolioView = {
  id: string;
  run_id: string;
  as_of: string;
  cash: number;
  method: string;
  constraints: Record<string, number>;
  checks: Record<string, Check | boolean>;
  metrics: {
    expected_excess_return_horizon: number;
    volatility_horizon: number;
    volatility_annualised: number;
    gross_exposure: number;
    holdings: number;
    turnover_vs_previous: number;
    estimated_transaction_cost: number;
    sector_allocation: Record<string, number>;
    backtest: Backtest | null;
    stress_tests: StressTest[];
  };
  explanation: Record<string, unknown> & { notes?: string[]; method?: string; excluded?: Record<string, string>; unknown_sector?: string | null };
  holdings: Holding[];
  disclosure: string;
};

export type Evaluation = {
  id: string;
  kind: string;
  model_version: string;
  created_at: string;
  split_manifest: {
    as_of: string;
    horizon: number;
    purging: string;
    grouping: string;
    folds: { fold: number; train_sessions: string[]; validation_sessions: string[]; train_samples: number; purged_samples: number; validation_samples: number; train_base_rate: number; l2_C?: number; calibration: string }[];
    features: string[];
    benchmark: Record<string, unknown>;
  };
  metrics: {
    target: string;
    horizon: number;
    validation_samples: number;
    validation_dates: number;
    positive_rate: number;
    models: Record<string, { brier: number; log_loss: number; auc: number | null }>;
    selected_model: string;
    brier: number;
    baseline_brier: number;
    brier_skill: number | null;
    reliability: { bin: string; mean_predicted: number; observed_rate: number; count: number }[];
    reliability_baseline: { bin: string; mean_predicted: number; observed_rate: number; count: number }[];
    skill_interval: { brier_skill_p05: number; brier_skill_p95: number; draws: number } | null;
    skill_significant: boolean;
    skill_statement: string;
    note: string;
  };
};

export type ShockComparisonRow = {
  company_code: string;
  sector: string;
  affected: boolean;
  baseline_probability: number | null;
  scenario_probability: number | null;
  delta: number | null;
  raw_model_delta: number | null;
  baseline_ci: (number | null)[] | null;
  scenario_ci: (number | null)[] | null;
  adjustments: { input: string; change: string; source: string; basis?: string; calibrated: boolean }[];
};

export type ShockDecision = {
  provenance: { tier: string; authenticated: boolean; basis: string; claimed_source_type: string; note: string };
  outcome?: "accepted" | "pending_verification" | "rejected" | "hypothetical";
  firewall_status?: string;
  reason_codes?: string[];
  explanation?: string;
  firewall_score?: number | null;
  resolved_companies?: string[];
  claims?: { id: string; company_code: string | null; metric: string; value: number | null; unit: string | null; status: string; statement: string }[];
  structured_event_applied?: boolean;
};

export type Shock = {
  id: string;
  baseline_run_id: string;
  scenario_run_id: string | null;
  mode: "official" | "hypothetical";
  status: string;
  decision: ShockDecision;
  error: string | null;
  created_at: string;
  feed_item: { id: string; content: string; claimed_source_type: string; provenance: ShockDecision["provenance"]; status: string } | null;
  run: RunSummary | null;
};

export type ShockComparison = {
  shock_id: string;
  mode: string;
  label: string | null;
  baseline_run_id: string;
  scenario_run_id: string | null;
  outcome: string;
  decision: ShockDecision;
  affected: string[];
  baseline_unchanged: boolean;
  companies: ShockComparisonRow[];
  portfolio: {
    baseline: { cash: number; weights: Record<string, number> } | null;
    scenario: { cash: number; weights: Record<string, number> } | null;
    changes: { company_code: string; baseline_weight: number; scenario_weight: number; change: number }[];
  };
  changed_evidence: { id: string; statement: string; status: string; metric: string }[];
  rationale: string[];
};

export type FirewallDecision = {
  id: number;
  item_type: string;
  item_id: string;
  status: string;
  trust_score: number;
  reason_codes: string[];
  details: Record<string, unknown> & { provenance_tier?: string; cluster?: Record<string, unknown> };
  cluster_id: string | null;
  version: string;
  document: { title: string; source_type: string; source_name: string; available_at: string | null; company_code: string | null; scenario_id: string | null; raw_text: string; clean_text: string } | null;
};

export type Commitment = { seq: number; record_type: string; ref_id: string; previous_hash: string; hash: string; created_at: string; payload?: Record<string, unknown> };

export type CompanyRow = { code: string; kind: string; sector: string; sector_declared: boolean; last_session: string | null; last_close: number | null; documents: number };
