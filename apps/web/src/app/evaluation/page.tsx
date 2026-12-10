"use client";

import { useState } from "react";
import clsx from "clsx";
import { Download, FileJson, Fingerprint, FlaskConical, GitBranch, History, Link2, ScrollText, ShieldCheck, Target, TrendingUp, Users } from "lucide-react";
import { ReliabilityChart } from "@/components/charts";
import { Badge, Button, EmptyState, ErrorNotice, HashText, KpiCard, LoadingBlock, Notice, PageHeader, Section, TableScroll } from "@/components/ui";
import { useWorkspace } from "@/components/WorkspaceProvider";
import { api, ApiError } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { pct, shortHash, timeAgo } from "@/lib/format";

const linkBtn = "inline-flex h-9 items-center gap-2 rounded-md border border-line bg-surface-2 px-3 text-[13px] font-medium text-ink hover:bg-subtle";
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
    <div className="space-y-6">
      <PageHeader
        eyebrow="Outcomes · integrity"
        title="Evaluation & Ledger"
        description="Walk-forward validation of the probability model on data available at the as-of date, and the append-only hash chain that commits every forecast set before any outcome is known."
        actions={run && (
          <div className="flex flex-wrap gap-2">
            <a className={linkBtn} href={`/api/v1/runs/${run.id}/export`} target="_blank" rel="noreferrer">
              <FileJson className="size-4 text-teal" aria-hidden="true" />
              Export run (JSON)
            </a>
            <a className={linkBtn} href={`/api/v1/runs/${run.id}/export?format=forecasts_csv`}>
              <Download className="size-4 text-teal" aria-hidden="true" />
              Forecasts CSV
            </a>
            <a className={linkBtn} href={`/api/v1/runs/${run.id}/export?format=portfolio_csv`}>
              <Download className="size-4 text-teal" aria-hidden="true" />
              Portfolio CSV
            </a>
            <a className={linkBtn} href="/api/v1/commitments/manifest" target="_blank" rel="noreferrer">
              <ScrollText className="size-4 text-teal" aria-hidden="true" />
              Ledger manifest
            </a>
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
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard label="Validation Brier (selected)" icon={Target} tone="accent" value={m.brier.toFixed(4)} hint="lower is better · 0.25 = coin flip" />
            <KpiCard label="Base-rate Brier" icon={FlaskConical} tone="info" value={m.baseline_brier.toFixed(4)} hint="always predicting the historical rate" />
            <KpiCard
              label="Brier skill"
              icon={TrendingUp}
              tone={m.skill_significant ? "good" : "warn"}
              value={m.brier_skill === null ? null : `${(m.brier_skill * 100).toFixed(2)}%`}
              hint={m.skill_interval ? `90% interval ${(m.skill_interval.brier_skill_p05 * 100).toFixed(2)}% to ${(m.skill_interval.brier_skill_p95 * 100).toFixed(2)}%` : "interval unavailable"}
            />
            <KpiCard label="Validation samples" icon={Users} tone="accent" value={`${m.validation_samples}`} hint={`${m.validation_dates} dates · ${pct(m.positive_rate)} outperformed`} />
          </div>
          <div className="grid gap-6 xl:grid-cols-2">
            <Section title="Reliability" icon={Target} aside="points on the diagonal = well calibrated">
              <div className="px-3 pt-3"><ReliabilityChart model={m.reliability} baseline={m.reliability_baseline} /></div>
              <TableScroll label="Reliability table">
                <table className="data">
                  <thead><tr><th>Bin</th><th className="num">Mean predicted</th><th className="num">Observed</th><th className="num">Samples</th></tr></thead>
                  <tbody>{m.reliability.map((r) => <tr key={r.bin}><td>{r.bin}</td><td className="num">{pct(r.mean_predicted)}</td><td className="num">{pct(r.observed_rate)}</td><td className="num">{r.count}</td></tr>)}</tbody>
                </table>
              </TableScroll>
            </Section>
            <Section title="Models compared on the same out-of-fold predictions" icon={FlaskConical}>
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
          <Section title="Walk-forward folds" icon={GitBranch}>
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

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_400px]">
        <Section title="Forecast commitment ledger" icon={Link2} aside={ledger.data ? `${ledger.data.total} records · newest first` : undefined}>
          <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3">
            <Button size="sm" icon={ShieldCheck} onClick={doVerify}>Verify hash chain</Button>
            <Button size="sm" variant="secondary" icon={FlaskConical} onClick={doTamper}>Run tamper demonstration</Button>
            {verify && <Badge tone={verify.valid ? "good" : "risk"}>{verify.valid ? `chain valid · ${verify.records} records · head ${shortHash(verify.head_hash)}` : `${verify.problems.length} problems`}</Badge>}
          </div>
          <div className="px-5 pt-3 empty:hidden"><ErrorNotice error={err ?? ledger.error} /></div>
          {tamper && (
            <div className="px-5 pt-3">
              {tamper.available ? (
                <Notice tone="warn">
                  In-memory copy: {tamper.change} in record #{tamper.tampered_record}. Before: {tamper.before?.valid ? "valid" : "invalid"} → after: {tamper.after?.valid ? "valid" : "INVALID"}
                  {tamper.after?.problems?.length ? ` (${tamper.after.problems.map((p) => `#${p.seq} ${p.problem}`).join("; ")})` : ""}. The stored ledger was not modified.
                </Notice>
              ) : <Notice tone="muted">{tamper.reason}</Notice>}
            </div>
          )}
          {ledger.loading ? <LoadingBlock rows={5} /> : !ledger.data?.items.length ? <EmptyState title="Ledger is empty" /> : (
            <ol aria-label="Commitments" className="relative px-5 py-4">
              {ledger.data.items.map((c, i) => {
                const broken = verify && !verify.valid && verify.problems.some((p) => p.seq === c.seq);
                const last = i === ledger.data!.items.length - 1;
                return (
                  <li key={c.seq} className="relative grid grid-cols-[28px_minmax(0,1fr)] gap-3 pb-4 last:pb-0">
                    {!last && <span aria-hidden="true" className="absolute left-[13px] top-7 h-[calc(100%-20px)] w-px bg-line-strong" />}
                    <span
                      className={clsx(
                        "num z-[1] grid size-7 place-items-center rounded-full border text-[11px] font-semibold",
                        broken ? "border-risk bg-risk-soft text-risk" : "border-teal/50 bg-teal-soft text-teal",
                      )}
                      aria-hidden="true"
                    >
                      {c.seq}
                    </span>
                    <div className="min-w-0 rounded-md border border-line bg-surface-2 px-3.5 py-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                        <span className="flex min-w-0 items-center gap-2">
                          <span className="sr-only">Record {c.seq}:</span>
                          <Badge tone={c.record_type.includes("scenario") ? "info" : "accent"}>{c.record_type.replaceAll("_", " ")}</Badge>
                          <span className="num truncate text-[12px] text-ink-2">{c.ref_id}</span>
                        </span>
                        <span className="num text-[11.5px] text-muted">{c.created_at.slice(0, 19).replace("T", " ")} UTC</span>
                      </div>
                      <dl className="mt-1.5 grid gap-x-4 gap-y-0.5 text-[11.5px] sm:grid-cols-2">
                        <div className="flex min-w-0 items-center gap-1.5">
                          <dt className="flex shrink-0 items-center gap-1 text-muted">
                            <Fingerprint className="size-3" aria-hidden="true" /> hash
                          </dt>
                          <dd className="min-w-0">
                            <HashText value={c.hash} chars={16} />
                          </dd>
                        </div>
                        <div className="flex min-w-0 items-center gap-1.5">
                          <dt className="shrink-0 text-muted">← previous</dt>
                          <dd className="min-w-0">
                            <HashText value={c.previous_hash} chars={16} />
                          </dd>
                        </div>
                      </dl>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
          <p className="border-t border-line px-5 py-2.5 text-[11.5px] leading-relaxed text-muted">{ledger.data?.limitation} There are no update or delete routes.</p>
        </Section>
        <Section title="Audit history" icon={History} aside="latest 25">
          {audit.error ? (
            <div className="p-5">
              <ErrorNotice error={audit.error} onRetry={audit.reload} />
            </div>
          ) : audit.loading ? (
            <LoadingBlock rows={5} />
          ) : !audit.data?.items.length ? (
            <EmptyState title="No audit events yet" />
          ) : (
            <ol className="max-h-[640px] overflow-y-auto px-5 py-4">
              {audit.data.items.map((a) => (
                <li key={a.id} className="relative border-l border-line-strong pb-3.5 pl-4 last:pb-0">
                  <span aria-hidden="true" className={clsx("absolute -left-[4.5px] top-1.5 size-2 rounded-full", a.action.includes("reject") || a.action.includes("fail") ? "bg-risk" : a.action.includes("accept") || a.action.includes("complete") ? "bg-good" : "bg-teal")} />
                  <div className="flex items-baseline justify-between gap-2 text-[12.5px]">
                    <span className="font-medium text-ink">{a.action.replaceAll("_", " ")}</span>
                    <span className="shrink-0 text-[11.5px] text-muted">{timeAgo(a.created_at)}</span>
                  </div>
                  <div className="num truncate text-[11.5px] text-muted">
                    {a.target ?? "—"} · {a.actor}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </Section>
      </div>
    </div>
  );
}
