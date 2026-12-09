"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { useWorkspace } from "@/components/WorkspaceProvider";
import { RunControl } from "@/components/RunControl";
import { ProbabilityHistogram } from "@/components/charts";
import { Badge, EmptyState, ErrorNotice, LoadingBlock, Notice, PageHeader, Section, Stat, StatRow, TableScroll } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { num, pct } from "@/lib/format";
import { useCurrentRunId } from "@/lib/useRun";
import type { FirewallDecision, ForecastList } from "@/lib/types";

type FwSummary = { by_status: Record<string, number>; quarantined_documents: number };
type SortKey = "company_code" | "probability" | "uncertainty" | "sector";

export default function OverviewPage() {
  const { ws, error, reload, connection } = useWorkspace();
  const { runId } = useCurrentRunId();
  const fc = useApi<ForecastList>(runId ? `/runs/${runId}/forecasts` : null);
  const fw = useApi<FwSummary>(ws?.dataset ? "/firewall/summary" : null);
  const flags = useApi<{ items: FirewallDecision[] }>(ws?.dataset ? "/firewall/decisions?limit=300&status=suspicious" : null);
  const quarantined = useApi<{ items: FirewallDecision[] }>(ws?.dataset ? "/firewall/decisions?limit=300&status=quarantined" : null);
  const [sector, setSector] = useState("all");
  const [dir, setDir] = useState("all");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "probability", desc: true });

  const flagByCompany = useMemo(() => {
    const m: Record<string, { suspicious: number; quarantined: number }> = {};
    for (const d of flags.data?.items ?? []) if (d.document?.company_code) (m[d.document.company_code] ??= { suspicious: 0, quarantined: 0 }).suspicious++;
    for (const d of quarantined.data?.items ?? []) if (d.document?.company_code) (m[d.document.company_code] ??= { suspicious: 0, quarantined: 0 }).quarantined++;
    return m;
  }, [flags.data, quarantined.data]);

  const items = fc.data?.items ?? [];
  const sectors = Array.from(new Set(items.map((i) => i.sector))).sort();
  const rows = items
    .filter((i) => sector === "all" || i.sector === sector)
    .filter((i) => dir === "all" || i.direction === dir || (dir === "excluded" && i.status === "excluded"))
    .filter((i) => !q || i.company_code.toLowerCase().includes(q.toLowerCase()))
    .sort((a, b) => {
      const av = a[sort.key] ?? -1;
      const bv = b[sort.key] ?? -1;
      const c = av < bv ? -1 : av > bv ? 1 : 0;
      return sort.desc ? -c : c;
    });
  const run = ws?.latest_completed_run;
  const f = (run?.summary?.forecast ?? {}) as { brier?: number; baseline_brier?: number; skill_significant?: boolean; selected_model?: string };
  const p = (run?.summary?.portfolio ?? {}) as { cash?: number; holdings?: number };
  const council = (run?.summary?.council ?? {}) as { mode?: string; skipped?: boolean };
  const probs = items.filter((i) => i.probability !== null).map((i) => i.probability!) ;

  const th = (key: SortKey, label: string, cls = "") => (
    <th className={cls} aria-sort={sort.key === key ? (sort.desc ? "descending" : "ascending") : "none"}>
      <button className="hover:text-ink" onClick={() => setSort((s) => ({ key, desc: s.key === key ? !s.desc : key !== "company_code" }))}>
        {label}
        {sort.key === key ? (sort.desc ? " ↓" : " ↑") : ""}
      </button>
    </th>
  );

  return (
    <div className="mx-auto max-w-[1280px] space-y-5">
      <PageHeader
        title="Research overview"
        description="Calibrated probabilities that each company beats the benchmark over the next 20 sessions, with the evidence, defences and paper portfolio behind them."
      />
      <ErrorNotice error={error} onRetry={reload} />
      {ws?.dataset?.namespace === "synthetic" && (
        <Notice tone="warn">
          Showing the <strong>synthetic test fixture</strong> (fictional SYN-* companies). These results test the pipeline; they are not official market
          analysis. Place the organiser dataset in <code>data/raw/</code> and import it on the Dataset page.
        </Notice>
      )}
      <RunControl />
      {connection === "connecting" ? (
        <LoadingBlock rows={3} />
      ) : connection === "offline" || connection === "error" ? null : !ws?.dataset ? (
        <Section>
          <EmptyState title="No dataset imported" action={<Link className="text-teal underline" href="/data">Go to Dataset & ingestion</Link>}>
            Import the official dataset (or the labelled synthetic fixture) to begin.
          </EmptyState>
        </Section>
      ) : (
        <>
          <StatRow>
            <Stat label="Companies" value={ws.dataset.counts.companies ?? "—"} hint={`cutoff ${ws.dataset.cutoff}`} />
            <Stat label="Evidence claims" value={num(ws.dataset.counts.claims, 0)} hint={`${num(ws.dataset.counts.documents, 0)} documents`} />
            <Stat
              label="Firewall blocked"
              value={fw.data ? (fw.data.by_status.quarantined ?? 0) + (fw.data.by_status.suspicious ?? 0) : "—"}
              hint="quarantined + suspicious items"
              tone="risk"
            />
            <Stat
              label="Validation Brier"
              value={f.brier !== undefined ? f.brier.toFixed(4) : "—"}
              hint={f.baseline_brier !== undefined ? `base rate ${f.baseline_brier.toFixed(4)} · ${f.skill_significant ? "reliable skill" : "no reliable skill"}` : "after first run"}
              tone={f.skill_significant ? "good" : "warn"}
            />
            <Stat label="Paper cash" value={p.cash !== undefined ? pct(p.cash) : "—"} hint={p.holdings !== undefined ? `${p.holdings} holdings` : undefined} />
            <Stat label="Council" value={council.mode ? council.mode.replaceAll("_", " ") : council.skipped ? "skipped" : "—"} hint={ws.health.llm.configured ? ws.health.llm.model : "no LLM key configured"} />
          </StatRow>

          {!run ? (
            <Section>
              <EmptyState title="No completed run yet">Start a research run to produce forecasts.</EmptyState>
            </Section>
          ) : (
            <div className="grid gap-5 lg:grid-cols-[1fr_340px]">
              <Section title="Companies" aside={`run ${run.id} · as of ${run.as_of}`}>
                <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
                  <label className="sr-only" htmlFor="q">Search company</label>
                  <input id="q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search code" className="w-36 rounded-md border border-line-strong bg-surface px-2 py-1 text-[13px]" />
                  <label className="sr-only" htmlFor="sector">Sector</label>
                  <select id="sector" value={sector} onChange={(e) => setSector(e.target.value)} className="rounded-md border border-line-strong bg-surface px-2 py-1 text-[13px]">
                    <option value="all">All sectors</option>
                    {sectors.map((s) => <option key={s}>{s}</option>)}
                  </select>
                  <label className="sr-only" htmlFor="dir">Direction</label>
                  <select id="dir" value={dir} onChange={(e) => setDir(e.target.value)} className="rounded-md border border-line-strong bg-surface px-2 py-1 text-[13px]">
                    <option value="all">All directions</option>
                    <option value="outperform">Leans outperform</option>
                    <option value="underperform">Leans underperform</option>
                    <option value="excluded">Excluded</option>
                  </select>
                  <span className="ml-auto text-[12px] text-muted">{rows.length} shown</span>
                </div>
                {fc.loading ? (
                  <LoadingBlock rows={8} />
                ) : fc.error ? (
                  <div className="p-4"><ErrorNotice error={fc.error} onRetry={fc.reload} /></div>
                ) : (
                  <TableScroll label="Company forecasts">
                    <table className="data">
                      <thead>
                        <tr>
                          {th("company_code", "Company")}
                          {th("sector", "Sector")}
                          {th("probability", "P(beats benchmark)", "num")}
                          {th("uncertainty", "90% band", "num")}
                          <th>Lean</th>
                          <th>Risk flags</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rows.map((r) => {
                          const fl = flagByCompany[r.company_code];
                          return (
                            <tr key={r.id}>
                              <td><Link className="font-medium text-teal hover:underline" href={`/companies/${r.company_code}`}>{r.company_code}</Link></td>
                              <td className="text-ink-2">{r.sector}</td>
                              <td className="num font-medium">{r.status === "committed" ? pct(r.probability) : "—"}</td>
                              <td className="num text-muted">{r.ci_low !== null ? `${pct(r.ci_low)}–${pct(r.ci_high)}` : "—"}</td>
                              <td>
                                {r.status === "excluded" ? (
                                  <Badge tone="muted" title={r.exclusion_reason ?? ""}>excluded</Badge>
                                ) : (
                                  <Badge tone={r.direction === "outperform" ? "good" : "neutral"}>{r.direction}</Badge>
                                )}
                              </td>
                              <td className="space-x-1">
                                {fl?.quarantined ? <Badge tone="risk">{fl.quarantined} quarantined</Badge> : null}
                                {fl?.suspicious ? <Badge tone="warn">{fl.suspicious} suspicious</Badge> : null}
                                {r.sector === "UNKNOWN" && <Badge tone="muted">no sector data</Badge>}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </TableScroll>
                )}
              </Section>
              <div className="space-y-5">
                <Section title="Forecast distribution" aside={`${probs.length} committed`}>
                  <div className="px-3 pt-3">
                    <ProbabilityHistogram values={probs} />
                  </div>
                  <p className="px-4 pb-3 pt-1 text-[12px] leading-relaxed text-muted">
                    Probabilities cluster near the historical base rate when validation finds no reliable skill — that is calibration working, not a bug.
                  </p>
                </Section>
                <Section title="How to read this">
                  <ul className="space-y-1.5 px-4 py-3 text-[12.5px] leading-relaxed text-ink-2">
                    <li>The probability comes from a statistical model validated on earlier data — never from a language model.</li>
                    <li>The band shows how much the estimate moves when the training history is resampled.</li>
                    <li>Every company is forecast or explicitly excluded; nothing is cherry-picked.</li>
                  </ul>
                </Section>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
