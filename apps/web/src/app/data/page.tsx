"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import clsx from "clsx";
import { ArrowRight, Ban, CalendarClock, CircleCheck, Database, FileArchive, FileText, FolderLock, Fingerprint, Layers, Upload, Building2, LineChart } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useApi } from "@/lib/hooks";
import { useWorkspace } from "@/components/WorkspaceProvider";
import { Badge, Button, EmptyState, ErrorNotice, HashText, KpiCard, LoadingBlock, Notice, PageHeader, Section, TableScroll, inputClass } from "@/components/ui";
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

const MAX_UPLOAD_MB = 25; // apps/api/app/config.py max_upload_bytes

/** Drag-and-drop (or browse) upload of a dataset .zip to POST /datasets/upload. Validation errors come from the backend verbatim. */
function UploadZone({ onDone, disabled }: { onDone: (msg: string) => void; disabled: boolean }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [namespace, setNamespace] = useState<"official" | "synthetic">("official");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const [localErr, setLocalErr] = useState<string | null>(null);

  function choose(f: File | undefined | null) {
    setErr(null);
    setLocalErr(null);
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".zip")) return setLocalErr(`“${f.name}” is not a .zip archive. Zip the dataset folder and try again.`);
    if (f.size > MAX_UPLOAD_MB * 1024 * 1024) return setLocalErr(`“${f.name}” is ${(f.size / 1048576).toFixed(1)} MB; the limit is ${MAX_UPLOAD_MB} MB. Place large datasets in data/raw/ and use “Import official data”.`);
    setFile(f);
  }
  async function upload() {
    if (!file) return;
    setBusy(true);
    setErr(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("namespace", namespace);
      const r = await api.post<{ dataset: DatasetSummary; created: boolean }>("/datasets/upload", fd, 300000);
      onDone(r.created ? `Uploaded and imported ${r.dataset.name} (${r.dataset.id}).` : `This dataset (${r.dataset.id}) was already imported; nothing changed.`);
      setFile(null);
    } catch (e) {
      setErr(e as ApiError);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-3 p-5">
      <div
        role="button"
        tabIndex={0}
        aria-label="Choose or drop a dataset .zip archive"
        aria-disabled={disabled || busy}
        onClick={() => !disabled && inputRef.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && !disabled && (e.preventDefault(), inputRef.current?.click())}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          if (!disabled) choose(e.dataTransfer.files?.[0]);
        }}
        className={clsx(
          "flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-8 text-center transition-colors",
          over ? "border-teal bg-teal-soft" : "border-line-strong bg-surface-2 hover:border-faint",
          (disabled || busy) && "cursor-not-allowed opacity-60",
        )}
      >
        <span className="grid size-11 place-items-center rounded-lg bg-teal-soft text-teal">
          {file ? <FileArchive className="size-5" aria-hidden="true" /> : <Upload className="size-5" aria-hidden="true" />}
        </span>
        {file ? (
          <>
            <div className="mt-3 text-[14px] font-medium text-ink">{file.name}</div>
            <div className="num text-[12px] text-muted">{(file.size / 1048576).toFixed(2)} MB · click to choose another</div>
          </>
        ) : (
          <>
            <div className="mt-3 text-[14px] font-medium text-ink">Drop a dataset .zip here, or click to browse</div>
            <div className="text-[12px] text-muted">Same folder layout as data/raw · up to {MAX_UPLOAD_MB} MB · evaluator-only folders are skipped</div>
          </>
        )}
        <input ref={inputRef} type="file" accept=".zip,application/zip" className="sr-only" tabIndex={-1} onChange={(e) => choose(e.target.files?.[0])} />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label htmlFor="ns" className="text-[12.5px] text-muted">
          Namespace
        </label>
        <select id="ns" value={namespace} onChange={(e) => setNamespace(e.target.value as "official" | "synthetic")} className={inputClass}>
          <option value="official">Official organiser data</option>
          <option value="synthetic">Synthetic / test data</option>
        </select>
        <Button icon={Upload} loading={busy} disabled={!file || disabled} onClick={upload} className="ml-auto">
          {busy ? "Uploading and validating…" : "Upload and import"}
        </Button>
      </div>
      {localErr && <Notice tone="risk">{localErr}</Notice>}
      <ErrorNotice error={err} />
    </div>
  );
}

function IngestSteps({ hasDataset, claims, hasRun }: { hasDataset: boolean; claims: number; hasRun: boolean }) {
  const steps = [
    { title: "Import", body: "Files hashed, schema mapped, cutoff applied", done: hasDataset },
    { title: "Validate evidence", body: hasDataset ? `Firewall screened every document; ${claims.toLocaleString()} claims in the evidence store (verified status on Evidence Explorer)` : "Firewall screening and claim verification", done: hasDataset && claims > 0 },
    { title: "Run research", body: hasRun ? "Forecasts committed to the ledger" : "Start a run from the overview", done: hasRun },
  ];
  return (
    <ol className="grid gap-3 md:grid-cols-3" aria-label="Ingestion progress">
      {steps.map((st, i) => (
        <li key={st.title} className={clsx("flex items-start gap-3 rounded-lg border p-4", st.done ? "border-good/35 bg-good-soft" : "border-line bg-surface")}>
          <span className={clsx("num grid size-7 shrink-0 place-items-center rounded-full text-[12px] font-semibold", st.done ? "bg-good text-canvas" : "border border-line-strong text-muted")}>
            {st.done ? <CircleCheck className="size-4" aria-hidden="true" /> : i + 1}
          </span>
          <span className="min-w-0">
            <span className="block text-[13.5px] font-semibold text-ink">
              {st.title}
              <span className="sr-only">{st.done ? " (complete)" : " (not yet)"}</span>
            </span>
            <span className="block text-[12px] leading-snug text-muted">{st.body}</span>
          </span>
          {i === 2 && !st.done && hasDataset && (
            <Link href="/" className="ml-auto inline-flex shrink-0 items-center gap-1 self-center text-[12.5px] font-medium text-teal hover:underline">
              Overview <ArrowRight className="size-3.5" aria-hidden="true" />
            </Link>
          )}
        </li>
      ))}
    </ol>
  );
}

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
    <div className="space-y-6">
      <PageHeader
        eyebrow="Data"
        title="Dataset & Ingestion"
        description="Frozen, anonymised dataset as imported: file hashes, schema mapping, cutoff, coverage and every rejected record. Evaluator-only folders (sealed outcomes, labels) are never read."
        actions={
          <>
            <Button icon={Database} onClick={() => runImport("official")} disabled={!!busy} loading={busy === "official"}>
              {busy === "official" ? "Importing…" : "Import official data"}
            </Button>
            <Button variant="secondary" onClick={() => runImport("fixture")} disabled={!!busy} loading={busy === "fixture"}>
              {busy === "fixture" ? "Importing…" : "Import synthetic fixture"}
            </Button>
          </>
        }
      />
      <ErrorNotice error={err} />
      {msg && <Notice tone="good">{msg}</Notice>}
      {ws && <IngestSteps hasDataset={!!ws.dataset} claims={ws.dataset?.counts.claims ?? 0} hasRun={!!ws.latest_completed_run} />}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <Section title="Upload a dataset archive" icon={Upload}>
          <UploadZone
            disabled={!!busy || !ws}
            onDone={(t) => {
              setMsg(t);
              reloadWs();
              m.reload();
            }}
          />
        </Section>
        <Section title="Or import from disk" icon={FolderLock}>
          <div className="space-y-3 p-5 text-[13px] leading-relaxed text-ink-2">
            <p>
              <strong className="text-ink">Official data:</strong> place the organiser files in <code className="num rounded bg-subtle px-1">data/raw/</code> (git-ignored) and choose “Import
              official data”. The importer hashes every file, maps columns, applies the cutoff and rejects anything dated after it.
            </p>
            <p>
              <strong className="text-ink">Synthetic fixture:</strong> fictional SYN-* companies for exercising the pipeline. Always labelled; never presented as official analysis.
            </p>
            <p className="text-[12px] text-muted">Imports are idempotent: an identical dataset (same hash) is detected and left unchanged. Evaluator-only folders (sealed outcomes, labels) are never read.</p>
          </div>
        </Section>
      </div>
      {!dsId && !m.loading && ws && (
        <Section>
          <EmptyState icon={Database} title="No dataset imported">
            Upload a .zip above, place the official organiser files in <code>data/raw/</code> and choose “Import official data”, or import the clearly labelled synthetic fixture for testing.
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
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-5">
            <KpiCard label="Cutoff T" icon={CalendarClock} tone="accent" value={man.cutoff} hint={man.cutoff_source} />
            <KpiCard label="Companies" icon={Building2} tone="info" value={`${man.companies.equities}`} hint={`${man.companies.missing_sector.length} without sector`} />
            <KpiCard label="Sessions" icon={LineChart} tone="accent" value={man.sessions.count.toLocaleString()} hint={`${man.sessions.first} → ${man.sessions.last}`} />
            <KpiCard label="Documents accepted" icon={FileText} tone="good" value={man.documents.accepted.toLocaleString()} hint={`${man.documents.after_cutoff} after cutoff rejected`} />
            <KpiCard label="Benchmark" icon={Layers} tone={man.benchmark.is_proxy ? "warn" : "info"} value={man.benchmark.code} hint={man.benchmark.is_proxy ? "Proxy — not official" : man.benchmark.label} />
          </div>
          {man.warnings.length > 0 && (
            <Notice tone="warn">
              <ul className="list-disc pl-4">
                {man.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </Notice>
          )}
          <Section
            title="Files"
            icon={Fingerprint}
            aside={
              <span className="flex items-center gap-1.5">
                dataset hash <HashText value={man.dataset_hash} chars={16} />
              </span>
            }
          >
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
                      <td className="min-w-[280px] text-[12px] text-muted">
                        {Object.entries(f.mapping)
                          .map(([k, v]) => `${k}←${v}`)
                          .join(", ") || f.notes.join("; ")}
                      </td>
                      <td>
                        <HashText value={f.sha256} chars={12} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
          </Section>
          <div className="grid gap-6 xl:grid-cols-2">
            <Section title="Rejected records" icon={Ban}>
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
            <Section title="Excluded evaluator-only files" icon={FolderLock}>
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
          <Section title="Documents by source type" icon={FileText}>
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
