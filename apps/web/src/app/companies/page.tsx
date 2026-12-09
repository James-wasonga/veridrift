"use client";

import Link from "next/link";
import { EmptyState, ErrorNotice, LoadingBlock, PageHeader, Section, TableScroll, Badge } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { num } from "@/lib/format";
import type { CompanyRow } from "@/lib/types";

export default function CompaniesPage() {
  const { data, error, loading, reload } = useApi<{ items: CompanyRow[]; benchmark: { code?: string; label?: string; is_proxy?: boolean } | null }>("/companies");
  return (
    <div className="mx-auto max-w-[1100px] space-y-5">
      <PageHeader title="Companies" description="Anonymised companies in the frozen dataset. Identities, dates and prices are used exactly as provided — never de-anonymised." />
      <ErrorNotice error={error} onRetry={reload} />
      <Section title="Universe" aside={data?.benchmark ? `Benchmark: ${data.benchmark.code}${data.benchmark.is_proxy ? " (internal proxy)" : ""}` : undefined}>
        {loading ? (
          <LoadingBlock rows={8} />
        ) : !data?.items.length ? (
          <EmptyState title="No companies">Import a dataset first.</EmptyState>
        ) : (
          <TableScroll label="Companies">
            <table className="data">
              <thead>
                <tr><th>Code</th><th>Type</th><th>Sector</th><th className="num">Last close</th><th>Last session</th><th className="num">Documents</th></tr>
              </thead>
              <tbody>
                {data.items.map((c) => (
                  <tr key={c.code}>
                    <td>{c.kind === "equity" ? <Link href={`/companies/${c.code}`} className="font-medium text-teal hover:underline">{c.code}</Link> : <span className="font-medium">{c.code}</span>}</td>
                    <td>{c.kind === "index" ? <Badge tone="muted">index</Badge> : "equity"}</td>
                    <td className="text-ink-2">{c.sector}{!c.sector_declared && c.kind === "equity" && <span className="ml-1 text-[11px] text-amber">(missing in dataset)</span>}</td>
                    <td className="num">{num(c.last_close)}</td>
                    <td className="num text-muted">{c.last_session ?? "—"}</td>
                    <td className="num">{c.documents}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
      </Section>
    </div>
  );
}
