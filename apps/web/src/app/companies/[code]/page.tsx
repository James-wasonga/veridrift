"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { Suspense, useMemo } from "react";
import { CiteChips, PointList } from "@/components/Citations";
import { IndexedLines } from "@/components/charts";
import { Badge, EmptyState, ErrorNotice, LoadingBlock, Notice, PageHeader, Section, TableScroll, statusTone } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { pct } from "@/lib/format";
import { useCurrentRunId } from "@/lib/useRun";
import type { AgentOutput, ForecastList } from "@/lib/types";
import { FEATURE_LABELS } from "@/lib/labels";

type Detail = {
  company: { code: string; sector: string; sector_declared: boolean };
  as_of: string;
  prices: { session: string; close: number; volume: number | null }[];
  benchmark: { code?: string; label?: string; is_proxy?: boolean; series: { session: string; close: number }[] };
  documents: { id: string; title: string; source_type: string; source_name: string; available_at: string | null; firewall_status: string }[];
};

const PCT_FEATURES = new Set(["mom_5", "mom_20", "mom_60", "rel_20", "rel_60", "vol_20", "dd_60"]);

function CompanyInner() {
  const { code } = useParams<{ code: string }>();
  const { runId } = useCurrentRunId();
  const detail = useApi<Detail>(`/companies/${encodeURIComponent(code)}`);
  const fc = useApi<ForecastList>(runId ? `/runs/${runId}/forecasts` : null);
  const agents = useApi<{ agents_mode: string; items: AgentOutput[] }>(runId ? `/runs/${runId}/agents?company=${encodeURIComponent(code)}` : null);
  const f = fc.data?.items.find((x) => x.company_code === code);
  const by = (r: string) => agents.data?.items.find((a) => a.role === r && a.round === 1) ?? agents.data?.items.find((a) => a.role === r);
  const judge = by("judge");

  const series = useMemo(() => {
    const d = detail.data;
    if (!d || !d.prices.length) return [];
    const tail = d.prices.slice(-250);
    const b = new Map(d.benchmark.series.map((x) => [x.session, x.close]));
    const a0 = tail[0].close;
    const b0 = b.get(tail[0].session);
    return tail.map((p) => ({ session: p.session, a: (p.close / a0) * 100, b: b0 && b.get(p.session) ? (b.get(p.session)! / b0) * 100 : null }));
  }, [detail.data]);

  return (
    <div className="mx-auto max-w-[1280px] space-y-5">
      <PageHeader
        title={code}
        description={detail.data ? `${detail.data.company.sector}${detail.data.company.sector_declared ? "" : " (sector missing in dataset — conservative unknown bucket)"} · data as of ${detail.data.as_of}` : "Company workspace"}
        actions={<Link href={`/council?company=${code}`} className="text-[13px] text-teal underline underline-offset-2">Open council debate</Link>}
      />
      <ErrorNotice error={detail.error ?? fc.error} onRetry={detail.reload} />
      <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
        <Section title="Price vs benchmark" aside="indexed to 100, last 250 sessions">
          <div className="px-3 pt-3">
            {detail.loading ? <LoadingBlock rows={6} /> : series.length ? <IndexedLines data={series} aLabel={code} bLabel={detail.data?.benchmark.series.length ? detail.data.benchmark.code : undefined} /> : <EmptyState title="No price history" />}
          </div>
          {detail.data && !detail.data.benchmark.series.length && <p className="px-4 pb-3 text-[12px] text-muted">The dataset declares no benchmark series; the model uses an internal equal-weight proxy (labelled as such).</p>}
        </Section>
        <Section title="Calibrated forecast">
          {fc.loading ? (
            <LoadingBlock rows={4} />
          ) : !f ? (
            <EmptyState title="No forecast yet">Run research from the overview.</EmptyState>
          ) : f.status === "excluded" ? (
            <div className="p-4"><Notice tone="muted">Excluded: {f.exclusion_reason}</Notice></div>
          ) : (
            <div className="space-y-3 p-4">
              <div>
                <div className="text-[12px] text-muted">Probability of beating {f.benchmark} over {f.horizon} sessions</div>
                <div className="num text-[34px] font-semibold leading-tight tracking-tight text-ink">{pct(f.probability)}</div>
                <div className="num text-[12.5px] text-ink-2">90% band {pct(f.ci_low)} – {pct(f.ci_high)} · leans {f.direction}</div>
              </div>
              <div className="relative h-2 rounded-full bg-subtle" aria-hidden="true">
                <div className="absolute h-2 rounded-full bg-teal/30" style={{ left: `${(f.ci_low ?? 0) * 100}%`, width: `${((f.ci_high ?? 0) - (f.ci_low ?? 0)) * 100}%` }} />
                <div className="absolute top-[-3px] h-[14px] w-[3px] rounded bg-teal" style={{ left: `calc(${(f.probability ?? 0) * 100}% - 1px)` }} />
                <div className="absolute top-[-3px] h-[14px] w-px bg-line-strong" style={{ left: "50%" }} />
              </div>
              <p className="text-[12px] leading-relaxed text-muted">{f.target}. Computed by {f.model_version} ({f.uncertainty_method}); the language-model council never sets this number.</p>
              <div className="text-[12px] text-ink-2">Evidence used: <CiteChips ids={f.evidence_ids} /></div>
            </div>
          )}
        </Section>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Section title="Judge's evidence-linked thesis" aside={judge ? <Badge tone={judge.mode === "llm" ? "good" : judge.mode === "failed" ? "risk" : "warn"}>{judge.mode.replaceAll("_", " ")}</Badge> : undefined}>
          <div className="space-y-3 p-4">
            {agents.loading ? <LoadingBlock rows={4} /> : !judge?.output ? <p className="text-[13px] text-muted">No council output for this run.</p> : (
              <>
                <div className="text-[12.5px] text-ink-2">Qualitative lean: <strong>{judge.output.direction?.replaceAll("_", " ")}</strong> <span className="text-muted">(separate from the calibrated probability)</span></div>
                <PointList points={judge.output.thesis} />
                {!!judge.output.unresolved_uncertainties?.length && (
                  <div>
                    <div className="text-[12px] font-medium text-ink">Unresolved uncertainties</div>
                    <ul className="mt-1 list-disc pl-5 text-[12.5px] text-ink-2">{judge.output.unresolved_uncertainties.map((u, i) => <li key={i}>{u}</li>)}</ul>
                  </div>
                )}
              </>
            )}
          </div>
        </Section>
        <Section title="Opposing arguments">
          <div className="grid gap-4 p-4 sm:grid-cols-2">
            <div>
              <div className="mb-1.5 text-[12px] font-medium uppercase tracking-wide text-teal">Bull case</div>
              <PointList points={by("bull")?.output?.arguments} empty="No bull arguments." />
            </div>
            <div>
              <div className="mb-1.5 text-[12px] font-medium uppercase tracking-wide text-risk">Bear case</div>
              <PointList points={by("bear")?.output?.arguments} empty="No bear arguments." />
            </div>
          </div>
        </Section>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Section title="Historical indicators used by the model" aside={f ? `as of ${f.as_of}` : undefined}>
          {f?.features ? (
            <TableScroll label="Model inputs">
              <table className="data">
                <tbody>
                  {Object.entries(f.features).map(([k, v]) => (
                    <tr key={k}>
                      <td className="text-ink-2">{FEATURE_LABELS[k] ?? k}</td>
                      <td className="num">{v === null ? "not available" : PCT_FEATURES.has(k) ? pct(v, 2) : v.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
          ) : <EmptyState title="No features yet" />}
        </Section>
        <Section title="Sources available at the as-of date" aside={detail.data ? `${detail.data.documents.length} documents` : undefined}>
          {detail.loading ? <LoadingBlock rows={5} /> : (
            <ul className="max-h-[420px] divide-y divide-line overflow-y-auto">
              {detail.data?.documents.map((d) => (
                <li key={d.id} className="flex items-start justify-between gap-3 px-4 py-2">
                  <div className="min-w-0">
                    <div className="truncate text-[13px] text-ink">{d.title || d.id.split(":").pop()}</div>
                    <div className="text-[11.5px] text-muted">{d.source_type} · {d.available_at ?? "undated"}</div>
                  </div>
                  <Badge tone={statusTone(d.firewall_status)}>{d.firewall_status}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </div>
  );
}

export default function CompanyPage() {
  return (
    <Suspense fallback={<LoadingBlock rows={8} />}>
      <CompanyInner />
    </Suspense>
  );
}
