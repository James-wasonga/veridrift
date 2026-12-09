"use client";

import { useState } from "react";
import { ReliabilityChart } from "@/components/charts";
import { Badge, Button, EmptyState, ErrorNotice, LoadingBlock, Notice, PageHeader, Section, Stat, StatRow, TableScroll } from "@/components/ui";
import { useWorkspace } from "@/components/WorkspaceProvider";
import { api, ApiError } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { pct, shortHash, timeAgo } from "@/lib/format";
import type { Commitment, Evaluation } from "@/lib/types";

type Verify = { valid: boolean; records: number; head_hash: string; problems: { seq: number; problem: string }[]; limitation: string };
type Tamper = { available: boolean; reason?: string; tampered_record?: number; change?: string; before?: { valid: boolean }; after?: { valid: boolean; problems: { seq: number; problem: string }[] } };
type Audit = { items: { id: number; actor: string; action: string; target: string | null; created_at: string }[] };

const MODEL_LABEL: Record<string, string> = { base_rate: "Historical base rate", logistic_raw: "Logistic regression (raw)", logistic_calibrated: "Logistic + Platt calibration" };

export default function EvaluationPage() {
  const { ws } = useWorkspace();
  const run = ws?.latest_completed_run;
  const evalId = (run?.summary?.forecast as { evaluation_id?: string } | undefined)?.evaluation_id;
  const ev = useApi<Evaluation>(evalId ? `/evaluations/${evalId}` : null);
  const ledger = useApi<{ total: number; items: Commitment[]; limitation: string }>("/commitments?limit=25");
  const audit = useApi<Audit>("/audit?limit=25");
  const [verify, setVerify] = useState<Verify | null>(null);
  const [tamper, setTamper] = useState<Tamper | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const m = ev.data?.metrics;

  async function doVerify() {
    setErr(null);
    try { setVerify(await api.get<Verify>("/commitments/verify")); } catch (e) { setErr(e as ApiError); }
  }
  async function doTamper() {
    setErr(null);
    try { setTamper(await api.get<Tamper>("/commitments/tamper-demo")); } catch (e) { setErr(e as ApiError); }
  }

  return (
    <div className="mx-auto max-w-[1280px] space-y-5">
      <PageHeader
        title="Evaluation & ledger"
        description="Walk-forward validation of the probability model on data available at the as-of date, and the append-only hash chain that commits every forecast set before any outcome is known."
        actions={run && (
          <div className="flex flex-wrap gap-2 text-[12.5px]">
            <a className="rounded-md border border-line-strong bg-surface px-2.5 py-1 hover:bg-subtle" href={`/api/v1/runs/${run.id}/export`} target="_blank" rel="noreferrer">Export run (JSON)</a>
            <a className="rounded-md border border-line-strong bg-surface px-2.5 py-1 hover:bg-subtle" href={`/api/v1/runs/${run.id}/export?format=forecasts_csv`}>Forecasts CSV</a>
            <a className="rounded-md border border-line-strong bg-surface px-2.5 py-1 hover:bg-subtle" href={`/api/v1/runs/${run.id}/export?format=portfolio_csv`}>Portfolio CSV</a>
            <a className="rounded-md border border-line-strong bg-surface px-2.5 py-1 hover:bg-subtle" href="/api/v1/commitments/manifest" target="_blank" rel="noreferrer">Ledger manifest</a>
          </div>
        )}
      />
      {!evalId ? (
        <Section><EmptyState title="No evaluation yet">Complete a research run first.</EmptyState></Section>
      ) : ev.loading ? (
        <LoadingBlock rows={6} />
      ) : ev.error ? (
        <ErrorNotice error={ev.error} onRetry={ev.reload} />
      ) : m && ev.data ? (
        <>
          <Notice tone={m.skill_significant ? "good" : "warn"}>
            <strong>{m.skill_statement}</strong> Selected model: {MODEL_LABEL[m.selected_model] ?? m.selected_model}. {m.note} These are historical validation scores, never
            scores on sealed future outcomes.
          </Notice>
          <StatRow>
            <Stat label="Validation Brier (selected)" value={m.brier.toFixed(4)} hint="lower is better · 0.25 = coin flip" />
            <Stat label="Base-rate Brier" value={m.baseline_brier.toFixed(4)} />
            <Stat label="Brier skill" value={m.brier_skill === null ? "N/A" : `${(m.brier_skill * 100).toFixed(2)}%`} hint={m.skill_interval ? `90% interval ${(m.skill_interval.brier_skill_p05 * 100).toFixed(2)}% to ${(m.skill_interval.brier_skill_p95 * 100).toFixed(2)}%` : "interval N/A"} tone={m.skill_significant ? "good" : "warn"} />
            <Stat label="Validation samples" value={m.validation_samples} hint={`${m.validation_dates} dates · ${pct(m.positive_rate)} outperformed`} />
          </StatRow>
          <div className="grid gap-5 lg:grid-cols-2">
            <Section title="Reliability" aside="points on the diagonal = well calibrated">
              <div className="px-3 pt-3"><ReliabilityChart model={m.reliability} baseline={m.reliability_baseline} /></div>
              <TableScroll label="Reliability table">
                <table className="data">
                  <thead><tr><th>Bin</th><th className="num">Mean predicted</th><th className="num">Observed</th><th className="num">Samples</th></tr></thead>
                  <tbody>{m.reliability.map((r) => <tr key={r.bin}><td>{r.bin}</td><td className="num">{pct(r.mean_predicted)}</td><td className="num">{pct(r.observed_rate)}</td><td className="num">{r.count}</td></tr>)}</tbody>
                </table>
              </TableScroll>
            </Section>
            <Section title="Models compared on the same out-of-fold predictions">
              <TableScroll label="Model comparison">
                <table className="data">
                  <thead><tr><th>Model</th><th className="num">Brier</th><th className="num">Log loss</th><th className="num">AUC</th></tr></thead>
                  <tbody>
                    {Object.entries(m.models).map(([k, v]) => (
                      <tr key={k}><td>{MODEL_LABEL[k] ?? k} {k === m.selected_model && <Badge tone="good">selected</Badge>}</td><td className="num">{v.brier.toFixed(4)}</td><td className="num">{v.log_loss.toFixed(4)}</td><td className="num">{v.auc === null ? "N/A" : v.auc.toFixed(3)}</td></tr>
                    ))}
                  </tbody>
                </table>
              </TableScroll>
              <div className="space-y-1 p-4 text-[12.5px] text-ink-2">
                <div><span className="text-muted">Target:</span> {m.target}</div>
                <div><span className="text-muted">Grouping:</span> {ev.data.split_manifest.grouping}</div>
                <div><span className="text-muted">Purging:</span> {ev.data.split_manifest.purging}</div>
                <div><span className="text-muted">Features:</span> {ev.data.split_manifest.features.join(", ")}</div>
                <div className="num text-muted">{ev.data.id} · {ev.data.model_version}</div>
              </div>
            </Section>
          </div>
          <Section title="Walk-forward folds">
            <TableScroll label="Folds">
              <table className="data">
                <thead><tr><th>Fold</th><th>Train sessions</th><th>Validation sessions</th><th className="num">Train</th><th className="num">Purged</th><th className="num">Validation</th><th className="num">Base rate</th><th>Calibration</th></tr></thead>
                <tbody>
                  {ev.data.split_manifest.folds.map((f) => (
                    <tr key={f.fold}><td className="num">{f.fold + 1}</td><td className="num text-[12px]">{f.train_sessions.join(" → ")}</td><td className="num text-[12px]">{f.validation_sessions.join(" → ")}</td><td className="num">{f.train_samples}</td><td className="num">{f.purged_samples}</td><td className="num">{f.validation_samples}</td><td className="num">{pct(f.train_base_rate)}</td><td className="text-[12px]">{f.calibration}</td></tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
          </Section>
        </>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[1fr_380px]">
        <Section title="Forecast commitment ledger" aside={ledger.data ? `${ledger.data.total} records` : undefined}>
          <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
            <Button size="sm" onClick={doVerify}>Verify hash chain</Button>
            <Button size="sm" variant="secondary" onClick={doTamper}>Run tamper demonstration</Button>
            {verify && <Badge tone={verify.valid ? "good" : "risk"}>{verify.valid ? `chain valid · ${verify.records} records · head ${shortHash(verify.head_hash)}` : `${verify.problems.length} problems`}</Badge>}
          </div>
          <div className="px-4 pt-2"><ErrorNotice error={err ?? ledger.error} /></div>
          {tamper && (
            <div className="px-4 pt-2">
              {tamper.available ? (
                <Notice tone="warn">
                  In-memory copy: {tamper.change} in record #{tamper.tampered_record}. Before: {tamper.before?.valid ? "valid" : "invalid"} → after: {tamper.after?.valid ? "valid" : "INVALID"}
                  {tamper.after?.problems?.length ? ` (${tamper.after.problems.map((p) => `#${p.seq} ${p.problem}`).join("; ")})` : ""}. The stored ledger was not modified.
                </Notice>
              ) : <Notice tone="muted">{tamper.reason}</Notice>}
            </div>
          )}
          {ledger.loading ? <LoadingBlock rows={5} /> : !ledger.data?.items.length ? <EmptyState title="Ledger is empty" /> : (
            <TableScroll label="Commitments">
              <table className="data">
                <thead><tr><th className="num">Seq</th><th>Type</th><th>Reference</th><th>Hash</th><th>Previous</th><th>Committed (UTC)</th></tr></thead>
                <tbody>
                  {ledger.data.items.map((c) => (
                    <tr key={c.seq}><td className="num">{c.seq}</td><td>{c.record_type.replaceAll("_", " ")}</td><td className="num text-[12px]">{c.ref_id}</td><td className="num text-[12px]">{shortHash(c.hash)}</td><td className="num text-[12px] text-muted">{shortHash(c.previous_hash)}</td><td className="num text-[12px]">{c.created_at.slice(0, 19)}</td></tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
          )}
          <p className="border-t border-line px-4 py-2 text-[11.5px] leading-relaxed text-muted">{ledger.data?.limitation} There are no update or delete routes.</p>
        </Section>
        <Section title="Audit history">
          {audit.loading ? <LoadingBlock rows={5} /> : (
            <ul className="max-h-[520px] divide-y divide-line overflow-y-auto">
              {audit.data?.items.map((a) => (
                <li key={a.id} className="px-4 py-2 text-[12.5px]">
                  <div className="text-ink">{a.action.replaceAll("_", " ")}</div>
                  <div className="num text-[11.5px] text-muted">{a.target ?? ""} · {a.actor} · {timeAgo(a.created_at)}</div>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </div>
  );
}
