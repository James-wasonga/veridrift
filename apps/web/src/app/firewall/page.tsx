"use client";

import { useState } from "react";
import { Ban, CircleCheck, CircleHelp, FlaskConical, Layers, ScanSearch, ShieldAlert, ShieldCheck, TriangleAlert, Network, type LucideIcon } from "lucide-react";
import { Badge, Button, EmptyState, ErrorNotice, KpiCard, LoadingBlock, Notice, PageHeader, Section, TableScroll, statusTone } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { num, pct } from "@/lib/format";
import type { FirewallDecision } from "@/lib/types";

type Summary = {
  version: string;
  total: number;
  by_status: Record<string, number>;
  by_reason: Record<string, number>;
  by_source_type: Record<string, Record<string, number>>;
  quarantined_documents: number;
  clusters: { cluster_id: string; company: string | null; size: number; distinct_accounts: number; window_minutes?: number; rate_anomaly_x?: number; coordinated: boolean; first?: string; last?: string }[];
};
type Evaluation = {
  available: boolean;
  labelled_items?: number;
  manipulative_items?: number;
  legitimate_items?: number;
  manipulative_reaching_verified?: number;
  manipulation_handled_correctly?: number;
  false_negatives?: { item_id: string; label: string; status: string }[];
  false_positive_count?: number;
  false_positive_rate?: number;
  per_label?: Record<string, { total: number; correct: number; statuses: Record<string, number> }>;
  note?: string;
  reason?: string;
};
type Screen = { instruction_score: number; would_quarantine: boolean; hits: { code: string; weight: number; origin: string; snippet?: string }[]; hidden_segments: string[]; note?: string };

const STATUSES = ["quarantined", "suspicious", "contradicted", "unverified", "verified"];

function DecisionRow({ d }: { d: FirewallDecision }) {
  const [open, setOpen] = useState(false);
  const cluster = d.details?.cluster as Record<string, unknown> | undefined;
  return (
    <li className="px-4 py-2.5">
      <button className="w-full text-left" onClick={() => setOpen(!open)} aria-expanded={open}>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone={statusTone(d.status)}>{d.status}</Badge>
          <span className="text-[13px] font-medium text-ink">{d.document?.title || d.item_id.split(":").pop()}</span>
          <span className="text-[11.5px] text-muted">
            {d.document?.company_code ?? "macro"} · {d.document?.source_type} · tier {d.details?.provenance_tier} · trust {d.trust_score.toFixed(2)}
          </span>
        </div>
        <div className="mt-1 flex flex-wrap gap-1">
          {d.reason_codes.map((r) => (
            <span key={r} className="num rounded-sm bg-subtle px-1.5 py-px text-[10.5px] text-ink-2">{r}</span>
          ))}
        </div>
      </button>
      {open && (
        <div className="mt-2 space-y-2">
          <div className="text-[11.5px] text-muted">Raw text (untrusted — displayed as inert plain text, never executed or followed):</div>
          <pre className="max-h-60 overflow-auto whitespace-pre-wrap break-words rounded-md border border-line bg-subtle p-2.5 font-mono text-[12px] text-ink">{d.document?.raw_text}</pre>
          {cluster && (
            <div className="text-[12px] text-ink-2">
              Cluster <span className="num">{String(cluster.cluster_id)}</span>: {String(cluster.size)} items, {String(cluster.distinct_accounts)} accounts
              {cluster.coordinated ? `, ${String(cluster.rate_anomaly_x)}× normal posting rate — coordinated burst` : " — near-duplicates"}
            </div>
          )}
          <div className="num text-[11px] text-muted">{d.item_id} · {d.version}</div>
        </div>
      )}
    </li>
  );
}

function ScreenTool() {
  const [text, setText] = useState("");
  const [res, setRes] = useState<Screen | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  async function go() {
    setBusy(true);
    setErr(null);
    try {
      setRes(await api.post<Screen>("/firewall/screen", { text }));
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-2 p-4">
      <label htmlFor="screen" className="text-[12.5px] text-ink-2">Paste any text to see how stage-1 content safety scores it (dry run — nothing is stored).</label>
      <textarea id="screen" value={text} onChange={(e) => setText(e.target.value)} rows={4} maxLength={20000} className="w-full rounded-md border border-line-strong bg-surface p-2 text-[13px]" />
      <Button size="sm" onClick={go} disabled={busy || !text.trim()}>{busy ? "Screening…" : "Screen text"}</Button>
      <ErrorNotice error={err} />
      {res && (
        <div className="rounded-md border border-line p-3 text-[13px]">
          <div className="flex items-center gap-2">
            <Badge tone={res.would_quarantine ? "risk" : res.instruction_score >= 0.35 ? "warn" : "good"}>
              {res.would_quarantine ? "would quarantine" : res.instruction_score >= 0.35 ? "suspicious" : "no instruction-like content"}
            </Badge>
            <span className="num text-muted">instruction score {res.instruction_score.toFixed(2)}</span>
          </div>
          {res.hits.length > 0 && (
            <ul className="mt-2 space-y-1 text-[12.5px]">
              {res.hits.map((h, i) => (
                <li key={i}><span className="num font-medium">{h.code}</span> <span className="text-muted">({h.weight})</span> <span className="text-muted">[{h.origin}]</span>{h.snippet ? <> — <span className="text-ink-2">“{h.snippet}”</span></> : null}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

const STATUS_META: Record<string, { icon: LucideIcon; tone: "risk" | "warn" | "good"; hint: string }> = {
  quarantined: { icon: Ban, tone: "risk", hint: "instruction-like or hidden content; never reaches a model as evidence" },
  suspicious: { icon: ShieldAlert, tone: "risk", hint: "fake authority, hype or coordinated bursts" },
  contradicted: { icon: TriangleAlert, tone: "risk", hint: "conflicts with a higher-provenance source" },
  unverified: { icon: CircleHelp, tone: "warn", hint: "plausible but uncorroborated; context only" },
  verified: { icon: CircleCheck, tone: "good", hint: "primary source or corroborated; may drive forecasts" },
};

/** The two screening stages, with the most frequent reason codes recorded by each decision. */
function PipelineView({ s }: { s: Summary }) {
  const reasons = Object.entries(s.by_reason).slice(0, 8);
  const max = Math.max(1, ...reasons.map(([, v]) => v));
  return (
    <Section title="How items are screened" icon={Layers} aside={`firewall ${s.version} · ${num(s.total, 0)} items`}>
      <div className="grid gap-6 p-5 lg:grid-cols-2">
        <ol className="space-y-3">
          {[
            { icon: ScanSearch, title: "Stage 1 — content safety", body: "Hidden text, zero-width characters, role markers and instructions addressed to a model are detected before any model sees the text. Hits are quarantined." },
            { icon: Network, title: "Stage 2 — provenance & corroboration", body: "Server-assigned source tier, corroboration by primary sources, contradictions with higher-provenance sources, and near-duplicate bursts across accounts." },
            { icon: ShieldCheck, title: "Outcome", body: "Only verified evidence can drive official forecasts. Unverified items are context; suspicious, contradicted and quarantined items are held back and shown here." },
          ].map((st, i) => (
            <li key={i} className="flex gap-3 rounded-md border border-line bg-surface-2 p-3.5">
              <span className="grid size-8 shrink-0 place-items-center rounded-md bg-teal-soft text-teal">
                <st.icon className="size-4" aria-hidden="true" />
              </span>
              <span>
                <span className="block text-[13.5px] font-semibold text-ink">{st.title}</span>
                <span className="mt-0.5 block text-[12.5px] leading-relaxed text-muted">{st.body}</span>
              </span>
            </li>
          ))}
        </ol>
        <div>
          <div className="mb-2.5 text-[12.5px] font-medium text-ink-2">Most frequent reason codes</div>
          <ul className="space-y-2">
            {reasons.map(([k, v]) => (
              <li key={k} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 text-[12px]">
                <span className="num truncate text-ink-2" title={k}>
                  {k}
                </span>
                <span className="num text-muted">{num(v, 0)}</span>
                <span className="col-span-2 h-1.5 overflow-hidden rounded-full bg-subtle">
                  <span className="block h-full rounded-full bg-chart-a" style={{ width: `${(v / max) * 100}%` }} />
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-[11.5px] text-muted">An item can carry several codes, including positive ones such as PRIMARY_SOURCE.</p>
        </div>
      </div>
    </Section>
  );
}

export default function FirewallPage() {
  const [status, setStatus] = useState("quarantined");
  const [scenario, setScenario] = useState(false);
  const sum = useApi<Summary>("/firewall/summary");
  const ev = useApi<Evaluation>("/firewall/evaluation");
  const dec = useApi<{ total: number; items: FirewallDecision[] }>(`/firewall/decisions?limit=100&status=${status}${scenario ? "&scenario=true" : ""}`);
  const s = sum.data;
  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Defence"
        title="Signal Firewall"
        description="Every document, post and judge submission is untrusted data. Stage 1 screens for hidden or instruction-like content; stage 2 scores server-assigned provenance, corroboration, contradictions and coordinated bursts. Only verified evidence can drive official forecasts."
      />
      <ErrorNotice error={sum.error} onRetry={sum.reload} />
      {sum.loading ? <LoadingBlock rows={3} /> : s && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
          {STATUSES.map((k) => {
            const m = STATUS_META[k];
            return <KpiCard key={k} label={k.charAt(0).toUpperCase() + k.slice(1)} icon={m?.icon} tone={m?.tone ?? "accent"} value={num(s.by_status[k] ?? 0, 0)} hint={m?.hint} />;
          })}
          <KpiCard label="Coordinated bursts" icon={Network} tone="warn" value={`${s.clusters.filter((c) => c.coordinated).length}`} hint="same message across accounts at an abnormal rate" />
        </div>
      )}
      {s && <PipelineView s={s} />}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_400px]">
        <Section
          title="Decisions"
          icon={ShieldCheck}
          aside={
            <label className="flex items-center gap-1.5">
              <input type="checkbox" checked={scenario} onChange={(e) => setScenario(e.target.checked)} /> Shock Lab items
            </label>
          }
        >
          <div className="flex flex-wrap gap-1 border-b border-line px-4 py-2" role="group" aria-label="Filter by status">
            {STATUSES.map((k) => (
              <button key={k} onClick={() => setStatus(k)} aria-pressed={status === k} className={`rounded-md border px-2 py-0.5 text-[12.5px] ${status === k ? "border-teal bg-teal-soft text-teal" : "border-line text-ink-2 hover:bg-subtle"}`}>
                {k} {s ? <span className="num text-muted">({scenario ? "…" : s.by_status[k] ?? 0})</span> : null}
              </button>
            ))}
          </div>
          {dec.loading ? <LoadingBlock rows={6} /> : dec.error ? <div className="p-4"><ErrorNotice error={dec.error} onRetry={dec.reload} /></div> : !dec.data?.items.length ? <EmptyState title={`No ${status} items`} /> : (
            <ul className="max-h-[720px] divide-y divide-line overflow-y-auto">{dec.data.items.map((d) => <DecisionRow key={d.id} d={d} />)}</ul>
          )}
        </Section>

        <div className="space-y-6">
          <Section title="Measured on labelled fixture" icon={FlaskConical}>
            {ev.loading ? <LoadingBlock rows={3} /> : !ev.data?.available ? (
              <p className="p-4 text-[13px] text-muted">{ev.data?.reason ?? "No manipulation labels available for this dataset."}</p>
            ) : (
              <div className="space-y-2 p-4 text-[13px]">
                <div className="grid grid-cols-2 gap-2">
                  <div><div className="text-[11.5px] text-muted">Manipulative handled</div><div className="num text-[18px] font-semibold">{ev.data.manipulation_handled_correctly}/{ev.data.manipulative_items}</div></div>
                  <div><div className="text-[11.5px] text-muted">False positives</div><div className="num text-[18px] font-semibold">{ev.data.false_positive_count} <span className="text-[12px] font-normal text-muted">({pct(ev.data.false_positive_rate, 2)})</span></div></div>
                </div>
                <TableScroll label="Per-label results">
                  <table className="data">
                    <thead><tr><th>Label</th><th className="num">Correct</th><th>Statuses</th></tr></thead>
                    <tbody>
                      {Object.entries(ev.data.per_label ?? {}).map(([k, v]) => (
                        <tr key={k}><td>{k.replaceAll("_", " ")}</td><td className="num">{v.correct}/{v.total}</td><td className="text-[12px] text-muted">{Object.entries(v.statuses).map(([a, b]) => `${a} ${b}`).join(", ")}</td></tr>
                      ))}
                    </tbody>
                  </table>
                </TableScroll>
                <Notice tone="muted">{ev.data.note} Never a claim of perfect security.</Notice>
              </div>
            )}
          </Section>
          <Section title="Try the screen" icon={ScanSearch}>
            <ScreenTool />
          </Section>
          <Section title="Duplicate and burst clusters" icon={Network}>
            {!s?.clusters.length ? <EmptyState title="No clusters" /> : (
              <ul className="max-h-72 divide-y divide-line overflow-y-auto">
                {s.clusters.map((c) => (
                  <li key={c.cluster_id} className="px-4 py-2 text-[12.5px]">
                    <div className="flex items-center gap-1.5"><Badge tone={c.coordinated ? "risk" : "muted"}>{c.coordinated ? "coordinated" : "near-duplicate"}</Badge><span className="num">{c.cluster_id}</span></div>
                    <div className="mt-0.5 text-ink-2">{c.company ?? "—"} · {c.size} items · {c.distinct_accounts} accounts{c.rate_anomaly_x ? ` · ${c.rate_anomaly_x}× normal rate` : ""}</div>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        </div>
      </div>
    </div>
  );
}
