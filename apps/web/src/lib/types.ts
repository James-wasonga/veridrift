// Response shapes returned by the FastAPI service (apps/api/app/routers).

export type Health = {
  status: string;
  environment: string;
  datasets: number;
  llm: { provider: string; model: string; configured: boolean };
  auth_required: boolean;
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
