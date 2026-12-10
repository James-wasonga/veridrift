"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import clsx from "clsx";
import { ArrowRight, Building2, FileText, Layers, LineChart, Search } from "lucide-react";
import { Badge, EmptyState, ErrorNotice, KpiCard, LoadingBlock, PageHeader, ProbabilityBar, Section, TableScroll, inputClass } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { num } from "@/lib/format";
import { useCurrentRunId } from "@/lib/useRun";
import type { CompanyRow, ForecastList } from "@/lib/types";

type Universe = { items: CompanyRow[]; benchmark: { code?: string; label?: string; is_proxy?: boolean } | null };

export default function CompaniesPage() {
  const { data, error, loading, reload } = useApi<Universe>("/companies");
  const { runId } = useCurrentRunId();
  const fc = useApi<ForecastList>(runId ? `/runs/${runId}/forecasts` : null);
  const [q, setQ] = useState("");
  const [sector, setSector] = useState("all");

  const forecastBy = useMemo(() => new Map((fc.data?.items ?? []).map((f) => [f.company_code, f])), [fc.data]);
  const equities = (data?.items ?? []).filter((c) => c.kind === "equity");
  const sectors = Array.from(new Set(equities.map((c) => c.sector))).sort();
  const docs = equities.reduce((s, c) => s + c.documents, 0);
  const missingSector = equities.filter((c) => !c.sector_declared).length;
  const rows = (data?.items ?? [])
    .filter((c) => sector === "all" || c.sector === sector)
    .filter((c) => !q || c.code.toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Research universe"
        title="Companies"
        description="Anonymised companies in the frozen dataset. Identities, dates and prices are used exactly as provided — never de-anonymised."
        meta={data?.benchmark ? <>Benchmark <span className="num text-ink-2">{data.benchmark.code}</span>{data.benchmark.is_proxy ? " (internal equal-weight proxy)" : ""}</> : undefined}
      />
      <ErrorNotice error={error} onRetry={reload} />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Companies" icon={Building2} tone="accent" value={data ? `${equities.length}` : error ? null : "…"} hint="equities in the anonymised universe" />
        <KpiCard label="Sectors" icon={Layers} tone="info" value={data ? `${sectors.length}` : error ? null : "…"} hint={missingSector ? `${missingSector} with no sector in the dataset (unknown bucket)` : "every company has a declared sector"} />
        <KpiCard label="Source documents" icon={FileText} tone="accent" value={data ? num(docs, 0) : error ? null : "…"} hint="filings, news, notes and posts available to the pipeline" />
        <KpiCard
          label="Forecasts in latest run"
          icon={LineChart}
          tone="good"
          value={fc.data ? `${fc.data.items.filter((f) => f.status === "committed").length}` : runId === null ? null : "…"}
          hint={fc.data ? `as of ${fc.data.as_of}` : "run research from the overview"}
        />
      </div>

      <Section title="Universe" icon={Building2} aside={data ? `${rows.length} of ${data.items.length} shown` : undefined}>
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-faint" aria-hidden="true" />
            <label htmlFor="co-q" className="sr-only">
              Search company code
            </label>
            <input id="co-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search company code" className={clsx(inputClass, "w-52 pl-8")} />
          </div>
          <label htmlFor="co-sector" className="sr-only">
            Sector
          </label>
          <select id="co-sector" value={sector} onChange={(e) => setSector(e.target.value)} className={inputClass}>
            <option value="all">All sectors</option>
            {sectors.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </div>
        {loading ? (
          <LoadingBlock rows={8} />
        ) : !data?.items.length ? (
          <EmptyState icon={Building2} title="No companies">
            Import a dataset on{" "}
            <Link href="/data" className="text-teal underline underline-offset-2">
              Dataset & Ingestion
            </Link>{" "}
            first.
          </EmptyState>
        ) : !rows.length ? (
          <EmptyState icon={Search} title="No companies match">
            Clear the search or choose another sector.
          </EmptyState>
        ) : (
          <TableScroll label="Companies">
            <table className="data">
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Type</th>
                  <th>Sector</th>
                  <th>Latest calibrated probability</th>
                  <th className="num">Last close</th>
                  <th>Last session</th>
                  <th className="num">Documents</th>
                  <th>
                    <span className="sr-only">Open</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => {
                  const f = forecastBy.get(c.code);
                  return (
                    <tr key={c.code}>
                      <td>
                        {c.kind === "equity" ? (
                          <Link href={`/companies/${c.code}`} className="num font-semibold text-teal hover:underline">
                            {c.code}
                          </Link>
                        ) : (
                          <span className="num font-semibold">{c.code}</span>
                        )}
                      </td>
                      <td>{c.kind === "index" ? <Badge tone="info">index</Badge> : <span className="text-ink-2">equity</span>}</td>
                      <td className="text-ink-2">
                        {c.sector_declared || c.kind !== "equity" ? c.sector : <Badge tone="warn" title="Sector missing in the dataset; treated as a conservative unknown bucket">no sector data</Badge>}
                      </td>
                      <td>{f?.status === "committed" ? <ProbabilityBar value={f.probability} low={f.ci_low} high={f.ci_high} /> : <span className="text-faint">{f ? "excluded" : "—"}</span>}</td>
                      <td className="num">{num(c.last_close)}</td>
                      <td className="num text-muted">{c.last_session ?? "—"}</td>
                      <td className="num">{c.documents}</td>
                      <td className="text-right">
                        {c.kind === "equity" && (
                          <Link href={`/companies/${c.code}`} aria-label={`Open ${c.code}`} className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[12.5px] font-medium text-teal hover:bg-teal-soft">
                            Open <ArrowRight className="size-3.5" aria-hidden="true" />
                          </Link>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </TableScroll>
        )}
      </Section>
    </div>
  );
}
