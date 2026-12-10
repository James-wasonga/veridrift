"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import clsx from "clsx";
import {
  ArrowRight,
  ArrowUpRight,
  Building2,
  CircleCheck,
  Database,
  FileCheck2,
  Gavel,
  History,
  LineChart,
  Play,
  RefreshCw,
  ScrollText,
  Search,
  ShieldCheck,
  ShieldHalf,
  Terminal,
  WifiOff,
  type LucideIcon,
} from "lucide-react";
import { useWorkspace } from "@/components/WorkspaceProvider";
import { RunResearchButton, RunStatusPanel, useResearchRun, RUN_STAGES } from "@/components/RunControl";
import { PerformanceChart, ProbabilityHistogram, usePerformanceLegend } from "@/components/charts";
import {
  Badge,
  Button,
  EmptyState,
  ErrorNotice,
  HashText,
  KpiCard,
  LoadingBlock,
  Meter,
  Notice,
  PageHeader,
  ProbabilityBar,
  Section,
  Skeleton,
  TableScroll,
  Tip,
  inputClass,
  statusLabel,
} from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { api, type ApiError } from "@/lib/api";
import { num, pct, signedPct, timeAgo } from "@/lib/format";
import type { AgentOutput, FirewallDecision, ForecastList, PortfolioView } from "@/lib/types";

type FwSummary = { total: number; by_status: Record<string, number>; quarantined_documents: number };
type ClaimCount = { total: number };
type Verify = { valid: boolean; records: number; head_hash: string | null; problems: unknown[]; limitation: string };
type AuditItem = { id: number; actor: string; action: string; target: string; created_at: string };
type SortKey = "company_code" | "probability" | "evidence" | "sector";

export default function OverviewPage() {
  const { ws, connection, reload } = useWorkspace();
  const runState = useResearchRun();
  const run = ws?.latest_completed_run ?? null;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Research intelligence"
        title="Research Overview"
        description={
          <>
            Evidence-driven probabilities. Transparent decisions.{" "}
            <span className="text-ink-2">Calibrated probability that each company outperforms the benchmark over the next 20 trading sessions.</span>
          </>
        }
        meta={
          ws?.dataset ? (
            <>
              <span className="inline-flex items-center gap-1.5">
                <Database className="size-3.5" aria-hidden="true" />
                {ws.dataset.name}
              </span>
              {run && (
                <>
                  <span className="inline-flex items-center gap-1.5">
                    <History className="size-3.5" aria-hidden="true" />
                    latest run <span className="num text-ink-2">{run.id}</span>
                  </span>
                  <span>
                    as of <span className="num text-ink-2">{run.as_of}</span> · {timeAgo(run.finished_at)}
                  </span>
                </>
              )}
            </>
          ) : undefined
        }
        actions={<RunResearchButton state={runState} />}
      />

      <RunStatusPanel state={runState} quietBlocked={connection !== "online" || !ws?.dataset} />

      {connection === "connecting" ? (
        <DashboardSkeleton />
      ) : connection === "offline" || connection === "error" ? (
        <OfflinePanel onRetry={reload} />
      ) : !ws?.dataset || !run ? (
        <Onboarding hasDataset={!!ws?.dataset} claims={ws?.dataset?.counts.claims ?? 0} runState={runState} onImported={reload} />
      ) : (
        <Dashboard runId={run.id} />
      )}
    </div>
  );
}

/* =============================================================== populated dashboard */

function Dashboard({ runId }: { runId: string }) {
  const { ws } = useWorkspace();
  const fc = useApi<ForecastList>(`/runs/${runId}/forecasts`);
  const pf = useApi<PortfolioView>(`/runs/${runId}/portfolio`);
  const agents = useApi<{ agents_mode: string | null; items: AgentOutput[] }>(`/runs/${runId}/agents`);
  const fw = useApi<FwSummary>("/firewall/summary");
  const verified = useApi<ClaimCount>("/claims?status=verified&limit=1");
  const allClaims = useApi<ClaimCount>("/claims?limit=1");
  const suspicious = useApi<{ items: FirewallDecision[]; total: number }>("/firewall/decisions?limit=300&status=suspicious");
  const quarantined = useApi<{ items: FirewallDecision[]; total: number }>("/firewall/decisions?limit=300&status=quarantined");

  const flags = useMemo(() => {
    const m: Record<string, { suspicious: number; quarantined: number }> = {};
    for (const d of suspicious.data?.items ?? []) if (d.document?.company_code) (m[d.document.company_code] ??= { suspicious: 0, quarantined: 0 }).suspicious++;
    for (const d of quarantined.data?.items ?? []) if (d.document?.company_code) (m[d.document.company_code] ??= { suspicious: 0, quarantined: 0 }).quarantined++;
    return m;
  }, [suspicious.data, quarantined.data]);

  const items = fc.data?.items ?? [];
  const committed = items.filter((i) => i.status === "committed");
  const benchmark = items[0]?.benchmark;
  const checks = pf.data ? Object.entries(pf.data.checks).filter(([, v]) => typeof v === "object") : [];
  const checksPass = checks.filter(([, v]) => (v as { ok: boolean }).ok).length;
  const blocked = fw.data ? (fw.data.by_status.quarantined ?? 0) + (fw.data.by_status.suspicious ?? 0) : null;
  const drawdownEvents = pf.data?.metrics.backtest?.drawdown_events?.length ?? null;

  return (
    <>
      {ws?.dataset?.namespace === "synthetic" && (
        <Notice tone="warn" title="Synthetic test fixture">
          Fictional SYN-* companies. These results exercise the full pipeline; they are not official market analysis. Import the organiser dataset on{" "}
          <Link href="/data" className="text-teal underline underline-offset-2">
            Dataset & Ingestion
          </Link>{" "}
          for official results.
        </Notice>
      )}

      {/* Row 1 — KPI cards (all values from stored results) */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Companies Analysed"
          icon={Building2}
          tone="accent"
          value={fc.data ? `${committed.length}` : fc.error ? null : <Skeleton className="h-8 w-16" />}
          hint={fc.data ? <>forecasts committed of {items.length} in universe · 20-session horizon{benchmark ? ` vs ${benchmark}` : ""}</> : "calibrated forecasts in the latest run"}
        />
        <KpiCard
          label="Verified Evidence"
          icon={FileCheck2}
          tone="info"
          value={verified.data ? num(verified.data.total, 0) : verified.error ? null : <Skeleton className="h-8 w-24" />}
          hint={
            verified.data && allClaims.data ? (
              <>
                claims verified against exact source passages ({pct(verified.data.total / Math.max(1, allClaims.data.total), 0)} of {num(allClaims.data.total, 0)})
              </>
            ) : (
              "claims verified against exact source passages"
            )
          }
        />
        <KpiCard
          label="Signal Firewall"
          icon={ShieldCheck}
          tone="warn"
          value={blocked !== null ? `${blocked}` : fw.error ? null : <Skeleton className="h-8 w-14" />}
          hint={
            fw.data ? (
              <>
                items blocked ({fw.data.by_status.quarantined ?? 0} quarantined, {fw.data.by_status.suspicious ?? 0} suspicious) of {num(fw.data.total, 0)} screened
              </>
            ) : (
              "documents and posts quarantined or flagged suspicious"
            )
          }
        />
        <KpiCard
          label="Risk Checks"
          icon={ShieldHalf}
          tone={pf.data ? (checksPass === checks.length ? "good" : "risk") : "accent"}
          value={pf.data ? `${checksPass}/${checks.length}` : pf.error ? null : <Skeleton className="h-8 w-14" />}
          hint={
            pf.data ? (
              <>
                portfolio constraints passing · cash {pct(pf.data.cash, 0)} · {drawdownEvents === null ? "no backtest" : drawdownEvents === 0 ? "no drawdown alerts in backtest" : `${drawdownEvents} drawdown alert${drawdownEvents === 1 ? "" : "s"} in backtest`}
              </>
            ) : (
              "risk governor constraint checks"
            )
          }
        />
      </div>

      {/* Row 2 — performance (≈65%) + research council (≈35%) */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.85fr)_minmax(0,1fr)]">
        <PerformanceCard pf={pf.data} error={pf.error} onRetry={pf.reload} />
        <CouncilCard agents={agents.data} error={agents.error} forecasts={items} summary={ws?.latest_completed_run?.summary} llmConfigured={!!ws?.health.llm.configured} model={ws?.health.llm.model} />
      </div>

      {/* Row 3 — company research signals */}
      <SignalsTable
        fc={fc}
        flags={flags}
        flagsPartial={[suspicious.data, quarantined.data].some((d) => !!d && d.total > d.items.length)}
      />

      {/* Row 4 — supporting information */}
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2 2xl:grid-cols-4">
        <LatestRunCard />
        <LedgerCard />
        <ActivityCard />
        <Section title="Forecast distribution" icon={LineChart} aside={`${committed.length} committed`}>
          <div className="px-3 pt-4">
            <ProbabilityHistogram values={committed.map((i) => i.probability!)} height={150} />
          </div>
          <p className="px-5 pb-4 pt-2 text-[12.5px] leading-relaxed text-muted">
            Probabilities cluster near the base rate when walk-forward validation finds no reliable skill — calibration working, not a bug.
          </p>
        </Section>
      </div>
    </>
  );
}

function PerformanceCard({ pf, error, onRetry }: { pf: PortfolioView | null; error: ApiError | null; onRetry: () => void }) {
  const bt = pf?.metrics.backtest;
  const legend = usePerformanceLegend("Paper portfolio (after costs)", "Benchmark (fully invested)");
  return (
    <Section
      title="Paper Portfolio Performance"
      icon={LineChart}
      aside={bt?.available ? <span className="num">{bt.start} → {bt.end}</span> : undefined}
      actions={
        <Link href="/portfolio" className="inline-flex items-center gap-1 text-[12.5px] font-medium text-teal hover:underline">
          Details <ArrowUpRight className="size-3.5" aria-hidden="true" />
        </Link>
      }
      className="flex flex-col"
    >
      {error ? (
        <div className="p-5">
          <ErrorNotice error={error} onRetry={onRetry} />
        </div>
      ) : !pf ? (
        <LoadingBlock rows={8} label="Loading portfolio" />
      ) : !bt?.available || !bt.equity_curve?.length ? (
        <EmptyState icon={LineChart} title="No backtest history for this run">
          The walk-forward paper backtest needs enough history before the as-of date. Run research on a dataset with a longer price history to see the
          simulated equity curve.
        </EmptyState>
      ) : (
        <div className="p-5">
          <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <MiniStat label="Portfolio return" value={signedPct(bt.portfolio.total_return)} tone={bt.portfolio.total_return >= 0 ? "good" : "risk"} />
            <MiniStat label="Benchmark return" value={signedPct(bt.benchmark.total_return)} tone={bt.benchmark.total_return >= 0 ? "good" : "risk"} />
            <MiniStat label="Sharpe (portfolio / bench)" value={`${bt.portfolio.sharpe?.toFixed(2) ?? "N/A"} / ${bt.benchmark.sharpe?.toFixed(2) ?? "N/A"}`} />
            <MiniStat label="Max drawdown (portfolio / bench)" value={`${pct(bt.portfolio.max_drawdown)} / ${pct(bt.benchmark.max_drawdown)}`} />
          </div>
          {legend}
          <div className="mt-3">
            <PerformanceChart data={bt.equity_curve} height={300} aLabel="Paper portfolio (after costs)" bLabel="Benchmark (fully invested)" />
          </div>
          <p className="mt-3 text-[12px] leading-relaxed text-muted">
            Historical walk-forward paper simulation on the frozen dataset: out-of-fold signals, trade at the next session, {bt.transaction_cost_bps} bps costs,{" "}
            {bt.rebalances} rebalances. Not a forecast or promise of future returns.
          </p>
        </div>
      )}
    </Section>
  );
}

function MiniStat({ label, value, tone }: { label: string; value: string; tone?: "good" | "risk" }) {
  return (
    <div className="rounded-md border border-line bg-surface-2 px-3 py-2.5">
      <div className="text-[11.5px] text-muted">{label}</div>
      <div className={clsx("num mt-0.5 text-[16px] font-semibold", tone === "good" ? "text-good" : tone === "risk" ? "text-risk" : "text-ink")}>{value}</div>
    </div>
  );
}

const LEAN_LABEL: Record<string, string> = { leans_outperform: "Leans outperform", leans_underperform: "Leans underperform", no_clear_edge: "No clear edge" };

function CouncilCard({
  agents,
  error,
  forecasts,
  summary,
  llmConfigured,
  model,
}: {
  agents: { agents_mode: string | null; items: AgentOutput[] } | null;
  error: ApiError | null;
  forecasts: ForecastList["items"];
  summary: Record<string, unknown> | undefined;
  llmConfigured: boolean;
  model?: string;
}) {
  const stats = useMemo(() => {
    if (!agents) return null;
    const items = agents.items;
    const judges = items.filter((i) => i.role === "judge" && i.output);
    const byCompany = new Map(forecasts.map((f) => [f.company_code, f.direction]));
    let agree = 0;
    let comparable = 0;
    const leans: Record<string, number> = {};
    let disagreements = 0;
    const cited = new Set<string>();
    for (const j of judges) {
      const d = j.output!.direction ?? "no_clear_edge";
      leans[d] = (leans[d] ?? 0) + 1;
      disagreements += j.output!.disagreements?.length ?? 0;
      const fdir = byCompany.get(j.company_code);
      if (d !== "no_clear_edge" && fdir) {
        comparable++;
        if ((d === "leans_outperform" && fdir === "outperform") || (d === "leans_underperform" && fdir === "underperform")) agree++;
      }
    }
    for (const i of items) for (const p of [...(i.output?.arguments ?? []), ...(i.output?.counterarguments ?? []), ...(i.output?.thesis ?? [])]) p.claim_ids.forEach((c) => cited.add(c));
    return { total: items.length, valid: items.filter((i) => i.valid).length, judges: judges.length, agree, comparable, leans, disagreements, cited: cited.size, mode: agents.agents_mode };
  }, [agents, forecasts]);
  const f = (summary?.forecast ?? {}) as { brier?: number; baseline_brier?: number; skill_significant?: boolean };

  return (
    <Section
      title="Research Council"
      icon={Gavel}
      actions={
        <Link href="/council" className="inline-flex items-center gap-1 text-[12.5px] font-medium text-teal hover:underline">
          Open council <ArrowUpRight className="size-3.5" aria-hidden="true" />
        </Link>
      }
    >
      {error ? (
        <div className="p-5">
          <ErrorNotice error={error} />
        </div>
      ) : !stats ? (
        <LoadingBlock rows={7} label="Loading council" />
      ) : stats.total === 0 ? (
        <EmptyState icon={Gavel} title="Council did not run">
          This run has no council outputs.
        </EmptyState>
      ) : (
        <div className="space-y-5 p-5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={stats.mode === "llm" ? "info" : "warn"} dot>
              {stats.mode === "llm" ? `LLM council · ${model}` : statusLabel(stats.mode ?? "unknown")}
            </Badge>
            <span className="text-[12.5px] text-muted">Bull · Bear · Quant · Forensic → Judge</span>
          </div>
          {!llmConfigured && stats.mode !== "llm" && (
            <p className="-mt-2 text-[12px] leading-relaxed text-muted">No LLM key configured: roles run as a labelled deterministic baseline over the same verified claims.</p>
          )}
          <Meter label="Agent outputs passing validation" value={stats.valid} total={stats.total} tone="good" detail="schema + every cited claim id must exist in the frozen evidence bundle" />
          <Meter
            label="Judge lean agrees with calibrated direction"
            value={stats.agree}
            total={stats.comparable}
            tone="info"
            detail={`compared where the judge took a side (${stats.comparable} of ${stats.judges}); the lean never sets the probability`}
          />
          <div>
            <div className="mb-2 text-[12.5px] text-ink-2">Judge leans</div>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(stats.leans).map(([k, v]) => (
                <Badge key={k} tone={k === "leans_outperform" ? "good" : k === "leans_underperform" ? "risk" : "muted"}>
                  {LEAN_LABEL[k] ?? statusLabel(k)} <span className="num">{v}</span>
                </Badge>
              ))}
            </div>
          </div>
          <dl className="grid grid-cols-2 gap-3 border-t border-line pt-4 text-[12.5px]">
            <div>
              <dt className="text-muted">Disagreements resolved</dt>
              <dd className="num mt-0.5 text-[18px] font-semibold text-ink">{stats.disagreements}</dd>
            </div>
            <div>
              <dt className="text-muted">Distinct claims cited</dt>
              <dd className="num mt-0.5 text-[18px] font-semibold text-ink">{stats.cited}</dd>
            </div>
            <div className="col-span-2">
              <dt className="text-muted">Forecast skill (walk-forward)</dt>
              <dd className="mt-1 flex flex-wrap items-center gap-2">
                {f.brier !== undefined ? (
                  <>
                    <span className="num text-ink">
                      Brier {f.brier.toFixed(4)} vs base {f.baseline_brier?.toFixed(4)}
                    </span>
                    <Badge tone={f.skill_significant ? "good" : "warn"}>{f.skill_significant ? "reliable skill" : "no reliable skill"}</Badge>
                  </>
                ) : (
                  <span className="text-faint">Unavailable</span>
                )}
              </dd>
            </div>
          </dl>
        </div>
      )}
    </Section>
  );
}

function SignalsTable({
  fc,
  flags,
  flagsPartial,
}: {
  fc: ReturnType<typeof useApi<ForecastList>>;
  flags: Record<string, { suspicious: number; quarantined: number }>;
  flagsPartial: boolean;
}) {
  const [q, setQ] = useState("");
  const [sector, setSector] = useState("all");
  const [dir, setDir] = useState("all");
  const [signal, setSignal] = useState("all");
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "probability", desc: true });
  const items = fc.data?.items ?? [];
  const sectors = Array.from(new Set(items.map((i) => i.sector))).sort();
  const signalOf = (code: string) => (flags[code]?.quarantined ? "quarantined" : flags[code]?.suspicious ? "suspicious" : "clear");
  const rows = items
    .filter((i) => sector === "all" || i.sector === sector)
    .filter((i) => dir === "all" || i.direction === dir || (dir === "excluded" && i.status === "excluded"))
    .filter((i) => signal === "all" || signalOf(i.company_code) === signal)
    .filter((i) => !q || i.company_code.toLowerCase().includes(q.toLowerCase()))
    .sort((a, b) => {
      const av = sort.key === "evidence" ? a.evidence_ids.length : (a[sort.key] ?? -1);
      const bv = sort.key === "evidence" ? b.evidence_ids.length : (b[sort.key] ?? -1);
      const c = av < bv ? -1 : av > bv ? 1 : 0;
      return sort.desc ? -c : c;
    });

  const th = (key: SortKey, label: string, cls = "") => (
    <th className={cls} aria-sort={sort.key === key ? (sort.desc ? "descending" : "ascending") : "none"}>
      <button className="inline-flex items-center gap-1 uppercase hover:text-ink" onClick={() => setSort((s) => ({ key, desc: s.key === key ? !s.desc : key !== "company_code" && key !== "sector" }))}>
        {label}
        <span aria-hidden="true" className={sort.key === key ? "text-teal" : "text-faint"}>
          {sort.key === key ? (sort.desc ? "↓" : "↑") : "↕"}
        </span>
      </button>
    </th>
  );

  return (
    <Section title="Company Research Signals" icon={Search} aside={fc.data ? `${rows.length} of ${items.length} shown · as of ${fc.data.as_of}` : undefined}>
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3">
        <div className="relative w-full sm:w-auto">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-faint" aria-hidden="true" />
          <label className="sr-only" htmlFor="sig-q">
            Search company code
          </label>
          <input id="sig-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search company code" className={clsx(inputClass, "w-full pl-8 sm:w-52")} />
        </div>
        <label className="sr-only" htmlFor="sig-sector">
          Sector
        </label>
        <select id="sig-sector" value={sector} onChange={(e) => setSector(e.target.value)} className={inputClass}>
          <option value="all">All sectors</option>
          {sectors.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <label className="sr-only" htmlFor="sig-dir">
          Direction
        </label>
        <select id="sig-dir" value={dir} onChange={(e) => setDir(e.target.value)} className={inputClass}>
          <option value="all">All directions</option>
          <option value="outperform">Leans outperform</option>
          <option value="underperform">Leans underperform</option>
          <option value="excluded">Excluded</option>
        </select>
        <label className="sr-only" htmlFor="sig-signal">
          Signal status
        </label>
        <select id="sig-signal" value={signal} onChange={(e) => setSignal(e.target.value)} className={inputClass}>
          <option value="all">All signal states</option>
          <option value="clear">No firewall flags</option>
          <option value="suspicious">Suspicious items</option>
          <option value="quarantined">Quarantined items</option>
        </select>
        {flagsPartial && <span className="text-[12px] text-amber">Signal status counts the first 300 flagged items per status; see Signal Firewall for all.</span>}
      </div>
      {fc.error ? (
        <div className="p-5">
          <ErrorNotice error={fc.error} onRetry={fc.reload} />
        </div>
      ) : fc.loading ? (
        <LoadingBlock rows={10} label="Loading forecasts" />
      ) : rows.length === 0 ? (
        <EmptyState icon={Search} title="No companies match these filters">
          Clear the search or choose a different sector, direction or signal state.
        </EmptyState>
      ) : (
        <>
        {/* Small screens: stacked cards (same rows, same order). */}
        <ul className="divide-y divide-line md:hidden" aria-label="Company forecasts (compact)">
          {rows.map((r) => {
            const fl = flags[r.company_code];
            return (
              <li key={r.id}>
                <Link href={`/companies/${r.company_code}`} className="block px-4 py-3 hover:bg-subtle">
                  <div className="flex items-center justify-between gap-2">
                    <span className="num font-semibold text-teal">{r.company_code}</span>
                    {r.status === "excluded" ? (
                      <Badge tone="muted">excluded</Badge>
                    ) : (
                      <Badge tone={r.direction === "outperform" ? "good" : "neutral"}>{r.direction === "outperform" ? "↑ outperform" : "↓ underperform"}</Badge>
                    )}
                  </div>
                  <div className="mt-0.5 text-[12px] text-muted">
                    {r.sector === "UNKNOWN" ? "no sector data" : r.sector} · {r.evidence_ids.length} cited · as of <span className="num">{r.as_of}</span>
                  </div>
                  {r.status === "committed" && (
                    <div className="mt-2">
                      <ProbabilityBar value={r.probability} low={r.ci_low} high={r.ci_high} />
                    </div>
                  )}
                  {(fl?.quarantined || fl?.suspicious) && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {fl.quarantined ? <Badge tone="risk">{fl.quarantined} quarantined</Badge> : null}
                      {fl.suspicious ? <Badge tone="warn">{fl.suspicious} suspicious</Badge> : null}
                    </div>
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
        <div className="hidden md:block">
        <TableScroll label="Company forecasts">
          <table className="data">
            <thead>
              <tr>
                {th("company_code", "Company")}
                {th("sector", "Sector")}
                {th("probability", "Calibrated probability")}
                <th className="num">90% band</th>
                <th>Direction</th>
                {th("evidence", "Evidence", "num")}
                <th>Signal status</th>
                <th>As of</th>
                <th>
                  <span className="sr-only">Details</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => {
                const fl = flags[r.company_code];
                return (
                  <tr key={r.id}>
                    <td>
                      <Link className="num font-semibold text-teal hover:underline" href={`/companies/${r.company_code}`}>
                        {r.company_code}
                      </Link>
                    </td>
                    <td className="text-ink-2">{r.sector === "UNKNOWN" ? <Badge tone="muted">no sector data</Badge> : r.sector}</td>
                    <td>{r.status === "committed" ? <ProbabilityBar value={r.probability} low={r.ci_low} high={r.ci_high} /> : <span className="text-faint">—</span>}</td>
                    <td className="num whitespace-nowrap text-muted">{r.ci_low !== null ? `${pct(r.ci_low)}–${pct(r.ci_high)}` : "—"}</td>
                    <td>
                      {r.status === "excluded" ? (
                        <Badge tone="muted" title={r.exclusion_reason ?? ""}>
                          excluded
                        </Badge>
                      ) : (
                        <Badge tone={r.direction === "outperform" ? "good" : "neutral"}>{r.direction === "outperform" ? "↑ outperform" : "↓ underperform"}</Badge>
                      )}
                    </td>
                    <td className="num text-ink-2">
                      <Tip content="Verified claims and price indicators that fed this forecast's model inputs">
                        <span tabIndex={0}>{r.evidence_ids.length} cited</span>
                      </Tip>
                    </td>
                    <td>
                      <span className="flex flex-wrap gap-1">
                        {fl?.quarantined ? <Badge tone="risk">{fl.quarantined} quarantined</Badge> : null}
                        {fl?.suspicious ? <Badge tone="warn">{fl.suspicious} suspicious</Badge> : null}
                        {!fl && (
                          <Badge tone="muted">
                            <CircleCheck className="size-3" aria-hidden="true" /> no flags
                          </Badge>
                        )}
                      </span>
                    </td>
                    <td className="num text-muted">{r.as_of}</td>
                    <td className="text-right">
                      <Link href={`/companies/${r.company_code}`} className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[12.5px] font-medium text-teal hover:bg-teal-soft" aria-label={`View ${r.company_code}`}>
                        View <ArrowRight className="size-3.5" aria-hidden="true" />
                      </Link>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TableScroll>
        </div>
        </>
      )}
    </Section>
  );
}

function LatestRunCard() {
  const { ws } = useWorkspace();
  const r = ws?.latest_run;
  return (
    <Section title="Latest run" icon={History} aside={r ? timeAgo(r.finished_at ?? r.created_at) : undefined}>
      {!r ? (
        <EmptyState title="No runs yet" />
      ) : (
        <div className="space-y-3 p-5 text-[13px]">
          <div className="flex items-center justify-between gap-2">
            <HashText value={r.id} chars={20} />
            <Badge tone={r.status === "completed" ? "good" : r.status === "failed" ? "risk" : "warn"} dot>
              {r.status}
            </Badge>
          </div>
          <ul className="space-y-1.5">
            {RUN_STAGES.map((s) => (
              <li key={s.key} className="flex items-center gap-2 text-ink-2">
                <CircleCheck className={clsx("size-3.5", r.status === "completed" ? "text-good" : "text-faint")} aria-hidden="true" />
                {s.label}
              </li>
            ))}
          </ul>
          <div className="text-[12px] text-muted">
            as of <span className="num">{r.as_of}</span> · {r.companies.length} companies · council {statusLabel(r.agents_mode ?? "—")}
          </div>
        </div>
      )}
    </Section>
  );
}

function LedgerCard() {
  const v = useApi<Verify>("/commitments/verify");
  return (
    <Section
      title="Ledger integrity"
      icon={ScrollText}
      actions={
        <Link href="/evaluation" className="text-[12.5px] font-medium text-teal hover:underline">
          Audit
        </Link>
      }
    >
      {v.error ? (
        <div className="p-5">
          <ErrorNotice error={v.error} onRetry={v.reload} />
        </div>
      ) : !v.data ? (
        <LoadingBlock rows={4} />
      ) : (
        <div className="space-y-3 p-5 text-[13px]">
          <div className="flex items-center gap-2">
            <Badge tone={v.data.valid ? "good" : "risk"} dot>
              {v.data.valid ? "hash chain valid" : "chain INVALID"}
            </Badge>
            <span className="num text-muted">{v.data.records} records</span>
          </div>
          <div>
            <div className="text-[12px] text-muted">Head hash (SHA-256)</div>
            <HashText value={v.data.head_hash} chars={18} />
          </div>
          <p className="text-[12px] leading-relaxed text-muted">Every forecast set is committed before outcomes are known. Detects edits to individual records; not an external timestamp.</p>
        </div>
      )}
    </Section>
  );
}

function ActivityCard() {
  const a = useApi<{ items: AuditItem[] }>("/audit?limit=6");
  return (
    <Section title="Recent activity" icon={History}>
      {a.error ? (
        <div className="p-5">
          <ErrorNotice error={a.error} onRetry={a.reload} />
        </div>
      ) : !a.data ? (
        <LoadingBlock rows={5} />
      ) : a.data.items.length === 0 ? (
        <EmptyState title="No activity yet" />
      ) : (
        <ol className="divide-y divide-line">
          {a.data.items.slice(0, 6).map((e) => (
            <li key={e.id} className="flex items-start justify-between gap-3 px-5 py-2.5 text-[12.5px]">
              <span className="min-w-0">
                <span className="block font-medium text-ink">{statusLabel(e.action)}</span>
                <span className="num block truncate text-muted">{e.target}</span>
              </span>
              <span className="shrink-0 text-muted">{timeAgo(e.created_at)}</span>
            </li>
          ))}
        </ol>
      )}
    </Section>
  );
}

/* =============================================================== states */

function DashboardSkeleton() {
  return (
    <div className="space-y-6" role="status" aria-label="Loading research overview">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="rounded-lg border border-line bg-surface p-5">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="mt-4 h-8 w-20" />
            <Skeleton className="mt-3 h-3 w-40" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.85fr)_minmax(0,1fr)]">
        <Skeleton className="h-[420px] w-full rounded-lg" />
        <Skeleton className="h-[420px] w-full rounded-lg" />
      </div>
    </div>
  );
}

function OfflinePanel({ onRetry }: { onRetry: () => void }) {
  return (
    <Section>
      <div className="grid gap-6 p-6 md:grid-cols-[auto_1fr] md:p-8">
        <span className="grid size-12 place-items-center rounded-lg bg-risk-soft text-risk">
          <WifiOff className="size-6" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <h2 className="text-[18px] font-semibold text-ink">The research service is offline</h2>
          <p className="mt-1.5 max-w-2xl text-[14px] leading-relaxed text-muted">
            This interface reached the web server, but the Veridrift research API on port 8000 is not answering. No research data is shown while it is
            offline — nothing here is cached or simulated. Start the backend, then retry.
          </p>
          <div className="mt-4 rounded-md border border-line bg-surface-2 p-4">
            <div className="mb-2 flex items-center gap-2 text-[12.5px] font-medium text-ink-2">
              <Terminal className="size-4" aria-hidden="true" /> Windows PowerShell, from the repository root
            </div>
            <pre className="num whitespace-pre-wrap break-all text-[12.5px] leading-relaxed text-ink">
              {`powershell -ExecutionPolicy Bypass -File scripts\\start-local.ps1\n# or only the API:\ncd apps\\api; .\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --port 8000 --timeout-keep-alive 75`}
            </pre>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button icon={RefreshCw} onClick={onRetry}>
              Retry connection
            </Button>
          </div>
        </div>
      </div>
    </Section>
  );
}

function Onboarding({ hasDataset, claims, runState, onImported }: { hasDataset: boolean; claims: number; runState: ReturnType<typeof useResearchRun>; onImported: () => void }) {
  const [importing, setImporting] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  async function importFixture() {
    setImporting(true);
    setErr(null);
    try {
      await api.post("/datasets/import", { source: "fixture" }, 300000);
      onImported();
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setImporting(false);
    }
  }
  const steps: { n: number; icon: LucideIcon; title: string; body: React.ReactNode; done: boolean; action?: React.ReactNode }[] = [
    {
      n: 1,
      icon: Database,
      title: "Import dataset",
      done: hasDataset,
      body: "Research uses only the frozen, anonymised dataset — the official organiser data in data/raw, or the clearly labelled synthetic fixture for testing.",
      action: !hasDataset && (
        <div className="flex flex-wrap gap-2">
          <Link href="/data" className="inline-flex h-9 items-center gap-2 rounded-md border border-accent bg-accent px-4 text-[13.5px] font-medium text-on-accent hover:bg-accent-hover">
            Open Dataset & Ingestion <ArrowRight className="size-4" aria-hidden="true" />
          </Link>
          <Button variant="secondary" loading={importing} onClick={importFixture}>
            Import synthetic fixture
          </Button>
        </div>
      ),
    },
    {
      n: 2,
      icon: FileCheck2,
      title: "Validate evidence",
      done: hasDataset && claims > 0,
      body: hasDataset ? (
        <>
          Import ran the Signal Firewall and stored <span className="num text-ink">{num(claims, 0)}</span> claims (source-text claims plus computed price indicators); each
          source claim is re-checked against its exact passage.
        </>
      ) : (
        "Runs automatically during import: the Signal Firewall screens every document, and each claim drawn from a source is re-checked against its exact passage."
      ),
    },
    {
      n: 3,
      icon: Play,
      title: "Run research",
      done: false,
      body: "Computes calibrated probabilities with walk-forward validation, runs the research council, builds the paper portfolio and commits it to the ledger.",
      action: hasDataset && <RunResearchButton state={runState} size="md" />,
    },
  ];
  return (
    <Section>
      <div className="p-6 md:p-8">
        <div className="max-w-2xl">
          <div className="text-[11.5px] font-semibold uppercase tracking-[0.14em] text-teal">Get started</div>
          <h2 className="mt-1 text-[20px] font-semibold text-ink">{hasDataset ? "Run your first research pass" : "Import a dataset to begin"}</h2>
          <p className="mt-1.5 text-[14px] leading-relaxed text-muted">
            Veridrift never uses external market data. Every probability, citation and portfolio weight is computed from the dataset you import — so research
            cannot start until one is present.
          </p>
        </div>
        <ol className="mt-6 grid gap-4 lg:grid-cols-3">
          {steps.map((s) => (
            <li key={s.n} className={clsx("flex flex-col rounded-lg border p-5", s.done ? "border-good/35 bg-good-soft" : "border-line bg-surface-2")}>
              <div className="flex items-center justify-between">
                <span className={clsx("grid size-10 place-items-center rounded-md", s.done ? "bg-good-soft text-good" : "bg-teal-soft text-teal")}>
                  <s.icon className="size-5" aria-hidden="true" />
                </span>
                <Badge tone={s.done ? "good" : "muted"}>{s.done ? "Complete" : `Step ${s.n}`}</Badge>
              </div>
              <h3 className="mt-4 text-[15px] font-semibold text-ink">{s.title}</h3>
              <p className="mt-1.5 flex-1 text-[13px] leading-relaxed text-muted">{s.body}</p>
              {s.action && <div className="mt-4">{s.action}</div>}
            </li>
          ))}
        </ol>
        {err && (
          <div className="mt-4">
            <ErrorNotice error={err} />
          </div>
        )}
      </div>
    </Section>
  );
}
