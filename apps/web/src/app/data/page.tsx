"use client";

import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useWorkspace } from "@/components/WorkspaceProvider";
import { Badge, Button, EmptyState, ErrorNotice, LoadingBlock, Notice, PageHeader, Section, Stat, StatRow, TableScroll } from "@/components/ui";
import type { DatasetSummary } from "@/lib/types";

type Manifest = {
  dataset: DatasetSummary;
  manifest: {
    cutoff: string;
    cutoff_source: string;
    dataset_hash: string;
    ingest_version: string;
    price_definition: string;
    benchmark: { code: string; label: string; is_proxy: boolean; official: boolean };
    files: { rel: string; sha256: string; size: number; role: string; rows: number; accepted: number; notes: string[]; mapping: Record<string, string> }[];
    excluded_evaluator_only_files: string[];
    companies: { equities: number; indices: string[]; missing_sector: string[] };
    sessions: { count: number; first: string; last: string };
    rejected_counts: Record<string, number>;
    documents: { accepted: number; after_cutoff: number; undated: number; by_source_type: Record<string, number> };
    rejected_records_sample: Record<string, unknown>[];
    warnings: string[];
    undated_policy: string;
  };
};

export default function DataPage() {
  const { ws, reload: reloadWs } = useWorkspace();
  const dsId = ws?.dataset?.id ?? null;
  const m = useApi<Manifest>(dsId ? `/datasets/${dsId}/manifest` : null);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const runImport = async (source: "fixture" | "official") => {
    setBusy(source);
    setErr(null);
    setMsg(null);
    try {
      const r = await api.post<{ dataset: DatasetSummary; created: boolean }>("/datasets/import", { source }, 300000);
      setMsg(r.created ? `Imported ${r.dataset.name} (${r.dataset.id}).` : `Dataset ${r.dataset.id} was already imported; nothing changed.`);
      reloadWs();
      m.reload();
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setBusy(null);
    }
  };

  const man = m.data?.manifest;
  return (
    <div className="mx-auto max-w-[1280px] space-y-5">
      <PageHeader
        title="Dataset & ingestion"
        description="Frozen, anonymised dataset as imported: file hashes, schema mapping, cutoff, coverage and every rejected record. Evaluator-only folders (sealed outcomes, labels) are never read."
        actions={
          <>
            <Button variant="secondary" onClick={() => runImport("official")} disabled={!!busy}>
              {busy === "official" ? "Importing…" : "Import official data"}
            </Button>
            <Button variant="secondary" onClick={() => runImport("fixture")} disabled={!!busy}>
              {busy === "fixture" ? "Importing…" : "Import synthetic fixture"}
            </Button>
          </>
        }
      />
      <ErrorNotice error={err} />
      {msg && <Notice tone="good">{msg}</Notice>}
      {!dsId && !m.loading && (
        <Section>
          <EmptyState title="No dataset imported">
            Place the official organiser files in <code>data/raw/</code> and choose “Import official data”, or import the clearly labelled synthetic fixture for testing.
          </EmptyState>
        </Section>
      )}
      {m.loading && <LoadingBlock rows={6} />}
      <ErrorNotice error={m.error} onRetry={m.reload} />
      {man && m.data && (
        <>
          {m.data.dataset.namespace === "synthetic" && (
            <Notice tone="warn">
              <strong>Synthetic fixture.</strong> Fictional companies and events generated for testing. Nothing on this page is official market data or analysis.
            </Notice>
          )}
          <StatRow>
            <Stat label="Cutoff T" value={man.cutoff} hint={man.cutoff_source} />
            <Stat label="Companies" value={man.companies.equities} hint={`${man.companies.missing_sector.length} without sector`} />
            <Stat label="Sessions" value={man.sessions.count} hint={`${man.sessions.first} → ${man.sessions.last}`} />
            <Stat label="Documents accepted" value={man.documents.accepted} hint={`${man.documents.after_cutoff} after cutoff rejected`} />
            <Stat label="Benchmark" value={man.benchmark.code} hint={man.benchmark.is_proxy ? "Proxy — not official" : man.benchmark.label} tone={man.benchmark.is_proxy ? "warn" : undefined} />
          </StatRow>
          {man.warnings.length > 0 && (
            <Notice tone="warn">
              <ul className="list-disc pl-4">
                {man.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </Notice>
          )}
          <Section title="Files" aside={<span className="num">dataset hash {man.dataset_hash.slice(0, 16)}…</span>}>
            <TableScroll label="Ingested files">
              <table className="data">
                <thead>
                  <tr>
                    <th>File</th>
                    <th>Role</th>
                    <th className="num">Rows</th>
                    <th className="num">Accepted</th>
                    <th>Column mapping</th>
                    <th>SHA-256</th>
                  </tr>
                </thead>
                <tbody>
                  {man.files.map((f) => (
                    <tr key={f.rel}>
                      <td className="font-medium">{f.rel}</td>
                      <td>
                        <Badge tone={f.role === "unrecognised" ? "risk" : "neutral"}>{f.role}</Badge>
                      </td>
                      <td className="num">{f.rows.toLocaleString()}</td>
                      <td className="num">{f.accepted.toLocaleString()}</td>
                      <td className="text-[12px] text-muted">
                        {Object.entries(f.mapping)
                          .map(([k, v]) => `${k}←${v}`)
                          .join(", ") || f.notes.join("; ")}
                      </td>
                      <td className="num font-mono text-[11.5px] text-muted">{f.sha256.slice(0, 12)}…</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
          </Section>
          <div className="grid gap-5 lg:grid-cols-2">
            <Section title="Rejected records">
              <div className="space-y-1 px-4 py-3 text-[13px]">
                {Object.entries(man.rejected_counts).map(([k, v]) => (
                  <div key={k} className="flex justify-between border-b border-line py-1 last:border-0">
                    <span className="text-ink-2">{k.replaceAll("_", " ")}</span>
                    <span className="num font-medium">{v}</span>
                  </div>
                ))}
                <div className="flex justify-between py-1">
                  <span className="text-ink-2">documents available after cutoff</span>
                  <span className="num font-medium">{man.documents.after_cutoff}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span className="text-ink-2">undated documents (policy: {man.undated_policy})</span>
                  <span className="num font-medium">{man.documents.undated}</span>
                </div>
              </div>
            </Section>
            <Section title="Excluded evaluator-only files">
              <div className="px-4 py-3 text-[13px] text-ink-2">
                {man.excluded_evaluator_only_files.length ? (
                  <ul className="space-y-1">
                    {man.excluded_evaluator_only_files.map((f) => (
                      <li key={f} className="font-mono text-[12px]">
                        {f}
                      </li>
                    ))}
                  </ul>
                ) : (
                  "None found."
                )}
                <p className="mt-2 text-[12px] text-muted">These paths match sealed/outcome/label patterns and are never read by research.</p>
              </div>
            </Section>
          </div>
          <Section title="Documents by source type">
            <div className="flex flex-wrap gap-2 px-4 py-3">
              {Object.entries(man.documents.by_source_type).map(([k, v]) => (
                <Badge key={k}>
                  {k.replaceAll("_", " ")} · {v}
                </Badge>
              ))}
            </div>
          </Section>
        </>
      )}
    </div>
  );
}
