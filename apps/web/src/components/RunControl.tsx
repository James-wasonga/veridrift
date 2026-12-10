"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { CircleCheck, CircleX, LoaderCircle, Play } from "lucide-react";
import clsx from "clsx";
import { api, ApiError } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { useWorkspace } from "./WorkspaceProvider";
import { Button, ErrorNotice, ProgressBar } from "./ui";

/** Baseline pipeline stages in execution order — the exact names registered in apps/api/services/pipeline_stages.py. */
export const RUN_STAGES: { key: string; label: string }[] = [
  { key: "calibrated forecast", label: "Calibrated forecast" },
  { key: "evidence bundles", label: "Evidence bundles" },
  { key: "linking forecast evidence", label: "Link evidence" },
  { key: "research council", label: "Research council" },
  { key: "risk governor", label: "Risk governor" },
  { key: "commitment ledger", label: "Commitment ledger" },
];

function stageIndex(stage: string | null | undefined) {
  if (stage === "completed") return RUN_STAGES.length;
  return RUN_STAGES.findIndex((st) => st.key === stage); // -1 for queued / starting
}

/** Start a baseline research run; exposes live state of the latest run (polled through the workspace). */
export function useResearchRun() {
  const { ws, reload, connection } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const [justFinished, setJustFinished] = useState<string | null>(null);
  const run = ws?.latest_run ?? null;
  const active = !!run && (run.status === "queued" || run.status === "running");
  const prev = useRef<{ id: string | null; active: boolean }>({ id: null, active: false });

  // Completion feedback: announce a run that finished while this page was open.
  useEffect(() => {
    const was = prev.current;
    if (run && was.id === run.id && was.active && !active && run.status === "completed") setJustFinished(run.id);
    prev.current = { id: run?.id ?? null, active };
  }, [run, active]);

  const blocked =
    connection === "offline" ? "The research API is offline." : connection === "error" ? "The research API returned an error." : !ws ? "Connecting to the research API…" : !ws.dataset ? "Import a dataset first (Dataset & Ingestion)." : active ? "A run is already in progress." : null;

  async function start() {
    setBusy(true);
    setErr(null);
    setJustFinished(null);
    try {
      await api.post("/runs", {});
      reload();
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setBusy(false);
    }
  }
  return { start, busy, err, run, active, blocked, justFinished, dismiss: () => setJustFinished(null) };
}

export function RunResearchButton({ state, size = "lg" }: { state: ReturnType<typeof useResearchRun>; size?: "md" | "lg" }) {
  const { start, busy, active, blocked } = state;
  return (
    <Button size={size} icon={active ? undefined : Play} loading={busy || active} onClick={start} disabled={!!blocked} title={blocked ?? "Run the full research pipeline on the active dataset"} aria-describedby="run-research-hint">
      {active ? "Research running…" : busy ? "Starting…" : "Run Research"}
    </Button>
  );
}

/** Live stage-by-stage progress, completion and failure feedback for the latest run. */
export function RunStatusPanel({ state }: { state: ReturnType<typeof useResearchRun> }) {
  const { run, active, err, justFinished, dismiss, blocked } = state;
  if (err) return <ErrorNotice error={err} />;
  if (active && run) {
    const idx = stageIndex(run.stage);
    return (
      <div className="rounded-lg border border-teal/30 bg-teal-soft p-4" role="status" aria-live="polite">
        <div className="flex flex-wrap items-center justify-between gap-2 text-[13.5px]">
          <span className="flex items-center gap-2 font-semibold text-ink">
            <LoaderCircle className="size-4 animate-spin text-teal" aria-hidden="true" />
            Research run in progress
            <span className="num font-normal text-muted">{run.id}</span>
          </span>
          <span className="num text-[12.5px] text-muted">
            stage: {run.stage} · {Math.round(run.progress * 100)}%
          </span>
        </div>
        <div className="mt-3">
          <ProgressBar value={run.progress} label="Run progress" />
        </div>
        <ol className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-[12.5px] sm:grid-cols-3 xl:grid-cols-6">
          {RUN_STAGES.map((s, i) => (
            <li key={s.key} className={clsx("flex items-center gap-1.5", i < idx ? "text-good" : i === idx ? "font-medium text-teal" : "text-faint")}>
              {i < idx ? <CircleCheck className="size-3.5" aria-hidden="true" /> : i === idx ? <LoaderCircle className="size-3.5 animate-spin" aria-hidden="true" /> : <span className="size-3.5 rounded-full border border-current" aria-hidden="true" />}
              {s.label}
            </li>
          ))}
        </ol>
      </div>
    );
  }
  if (run?.status === "failed")
    return (
      <div role="alert" className="flex items-start gap-3 rounded-lg border border-risk/40 bg-risk-soft px-4 py-3 text-[13.5px]">
        <CircleX className="mt-0.5 size-4 shrink-0 text-risk" aria-hidden="true" />
        <div>
          <div className="font-semibold text-risk">Latest research run failed</div>
          <div className="mt-0.5 text-ink-2">
            <span className="num">{run.id}</span> at stage “{run.stage}”: {run.error ?? "no error message recorded"}. Earlier completed results remain available.
          </div>
        </div>
      </div>
    );
  if (justFinished)
    return (
      <div role="status" className="flex items-start justify-between gap-3 rounded-lg border border-good/35 bg-good-soft px-4 py-3 text-[13.5px]">
        <span className="flex items-start gap-3">
          <CircleCheck className="mt-0.5 size-4 shrink-0 text-good" aria-hidden="true" />
          <span className="text-ink-2">
            <strong className="text-ink">Research run completed.</strong> <span className="num">{justFinished}</span> committed its forecasts and paper portfolio to the ledger. The
            dashboard now shows its results.
          </span>
        </span>
        <button className="shrink-0 text-[12.5px] text-muted underline underline-offset-2 hover:text-ink" onClick={dismiss}>
          Dismiss
        </button>
      </div>
    );
  if (blocked && !active)
    return (
      <p id="run-research-hint" className="text-[12.5px] text-muted">
        {blocked}
        {blocked.startsWith("Import") && (
          <>
            {" "}
            <Link href="/data" className="text-teal underline underline-offset-2">
              Go to Dataset & Ingestion
            </Link>
          </>
        )}
      </p>
    );
  return null;
}

/** Compact run summary used on secondary screens. */
export function RunControl({ compact = false }: { compact?: boolean }) {
  const state = useResearchRun();
  const run = state.run;
  return (
    <div className={compact ? "space-y-3" : "space-y-3 rounded-lg border border-line bg-surface p-4 shadow-card"}>
      <div className="flex flex-wrap items-center gap-3">
        <RunResearchButton state={state} size="md" />
        <span className="text-[12.5px] text-muted">
          {run ? (
            <>
              Latest <span className="num text-ink-2">{run.id}</span> · {run.status} · as of <span className="num">{run.as_of}</span>
              {run.finished_at ? ` · ${timeAgo(run.finished_at)}` : ""}
            </>
          ) : (
            "No research run yet."
          )}
        </span>
      </div>
      <RunStatusPanel state={state} />
    </div>
  );
}
