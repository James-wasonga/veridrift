"use client";

import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { useWorkspace } from "./WorkspaceProvider";
import { Badge, Button, ErrorNotice, ProgressBar, statusTone } from "./ui";

/** Start a baseline research run and show live progress of the latest run (polled via the workspace). */
export function RunControl({ compact = false }: { compact?: boolean }) {
  const { ws, reload } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const run = ws?.latest_run;
  const active = run && (run.status === "queued" || run.status === "running");

  async function start() {
    setBusy(true);
    setErr(null);
    try {
      await api.post("/runs", {});
      reload();
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={compact ? "" : "rounded-lg border border-line bg-surface px-4 py-3"}>
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={start} disabled={busy || !!active || !ws?.dataset} aria-describedby="run-help">
          {active ? "Run in progress" : busy ? "Starting…" : "Start research run"}
        </Button>
        {run ? (
          <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2 text-[12.5px] text-ink-2">
            <Badge tone={statusTone(run.status)}>{run.status}</Badge>
            <span className="num">{run.id}</span>
            <span className="text-muted">as of {run.as_of} · {active ? run.stage : `finished ${timeAgo(run.finished_at)}`}</span>
          </div>
        ) : (
          <span className="text-[12.5px] text-muted">No research run yet.</span>
        )}
      </div>
      {active && (
        <div className="mt-2.5">
          <ProgressBar value={run!.progress} label="Run progress" />
          <div className="mt-1 text-[12px] text-muted">
            Stage: {run!.stage} · {Math.round(run!.progress * 100)}%
          </div>
        </div>
      )}
      {run?.status === "failed" && <div className="mt-2"><ErrorNotice error={new Error(`Run failed: ${run.error}`)} /></div>}
      {!compact && (
        <p id="run-help" className="mt-2 text-[12px] leading-relaxed text-muted">
          A run freezes the as-of date, builds verified evidence bundles, computes calibrated probabilities with walk-forward validation, runs the
          research council, builds the paper portfolio and commits everything to the hash-chain ledger.
        </p>
      )}
      <div className="mt-2"><ErrorNotice error={err} /></div>
    </div>
  );
}
