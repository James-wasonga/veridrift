"use client";

import * as Tabs from "@radix-ui/react-tabs";
import { useState } from "react";
import { useCitations } from "@/components/Citations";
import { Badge, Button, EmptyState, ErrorNotice, LoadingBlock, PageHeader, Section, TableScroll, statusTone } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { Claim } from "@/lib/types";

type ClaimPage = { total: number; limit: number; offset: number; items: Claim[]; metrics: string[] };
type SearchHit = {
  passage_id: string;
  text: string;
  locator: string;
  quarantined: boolean;
  document: { id: string; title: string; source_type: string; available_at: string | null; firewall_status: string; company_code: string | null; provenance_tier: string };
};
type Contradiction = { id: number; metric: string; period: string; resolution: string; values: number[]; claim_a: Claim | null; claim_b: Claim | null };
type DocRow = { id: string; title: string; company_code: string | null; source_type: string; source_name: string; available_at: string | null; firewall_status: string; reason_codes: string[]; provenance_tier: string; preview: string };
type Passages = { items: { id: string; locator: string; text: string; quarantined: boolean; quarantine_reason: string | null }[] };

const input = "rounded-md border border-line-strong bg-surface px-2 py-1 text-[13px]";

function highlight(text: string, terms: string[]) {
  if (!terms.length) return text;
  const re = new RegExp(`(${terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "gi");
  return text.split(re).map((part, i) => (i % 2 === 1 ? <mark key={i} className="evidence">{part}</mark> : part));
}

function ClaimsTab() {
  const { open } = useCitations();
  const [company, setCompany] = useState("");
  const [metric, setMetric] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const params = new URLSearchParams({ limit: "50", offset: String(offset) });
  if (company) params.set("company", company.trim().toUpperCase());
  if (metric) params.set("metric", metric);
  if (status) params.set("status", status);
  if (q) params.set("q", q);
  const { data, error, loading, reload } = useApi<ClaimPage>(`/claims?${params}`);
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
        <input aria-label="Company code" placeholder="Company e.g. SYN-A01" value={company} onChange={(e) => { setCompany(e.target.value); setOffset(0); }} className={`${input} w-40`} />
        <select aria-label="Metric" value={metric} onChange={(e) => { setMetric(e.target.value); setOffset(0); }} className={input}>
          <option value="">All metrics</option>
          {(data?.metrics ?? []).map((m) => <option key={m}>{m}</option>)}
        </select>
        <select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }} className={input}>
          <option value="">All statuses</option>
          {["verified", "uncertain", "contradicted", "rejected", "unsupported"].map((s) => <option key={s}>{s}</option>)}
        </select>
        <input aria-label="Text filter" placeholder="Statement contains…" value={q} onChange={(e) => { setQ(e.target.value); setOffset(0); }} className={`${input} w-48`} />
        <span className="ml-auto text-[12px] text-muted">{data ? `${data.total} claims` : ""}</span>
      </div>
      <ErrorNotice error={error} onRetry={reload} />
      {loading ? <LoadingBlock rows={8} /> : !data?.items.length ? <EmptyState title="No claims match" /> : (
        <TableScroll label="Claims">
          <table className="data">
            <thead><tr><th>Statement</th><th>Status</th><th>Source</th><th>Available</th></tr></thead>
            <tbody>
              {data.items.map((c) => (
                <tr key={c.id}>
                  <td>
                    <button className="text-left text-ink hover:text-teal hover:underline" onClick={() => open(c.id)}>{c.statement}</button>
                    <div className="num text-[11px] text-muted">{c.id}{c.formula ? " · derived" : ""}{c.hedged ? " · hedged" : ""}</div>
                  </td>
                  <td><Badge tone={statusTone(c.status)}>{c.status}</Badge></td>
                  <td className="text-[12px] text-ink-2">{c.source_type ?? (c.formula ? "computed" : "—")}</td>
                  <td className="num whitespace-nowrap text-[12px] text-muted">{c.available_at?.slice(0, 16) ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      )}
      {data && data.total > 50 && (
        <div className="flex items-center justify-end gap-2 border-t border-line px-4 py-2">
          <Button size="sm" variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>Previous</Button>
          <span className="num text-[12px] text-muted">{offset + 1}–{Math.min(offset + 50, data.total)} of {data.total}</span>
          <Button size="sm" variant="secondary" disabled={offset + 50 >= data.total} onClick={() => setOffset(offset + 50)}>Next</Button>
        </div>
      )}
    </div>
  );
}

function SearchTab() {
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  const { data, error, loading } = useApi<{ items: SearchHit[]; total: number; terms?: string[] }>(q.length >= 2 ? `/evidence/search?q=${encodeURIComponent(q)}` : null);
  return (
    <div>
      <form className="flex flex-wrap gap-2 border-b border-line px-4 py-2.5" onSubmit={(e) => { e.preventDefault(); setQ(draft.trim()); }}>
        <label htmlFor="fts" className="sr-only">Search passages</label>
        <input id="fts" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Search all passages, e.g. repo rate, auditor, margin" className={`${input} min-w-[260px] flex-1`} />
        <Button type="submit" size="sm">Search</Button>
      </form>
      <ErrorNotice error={error} />
      {!q ? <EmptyState title="Full-text search">Searches the passage index of the official corpus (scenario items are excluded).</EmptyState> : loading ? <LoadingBlock rows={6} /> : !data?.items.length ? <EmptyState title="No passages found" /> : (
        <ul className="divide-y divide-line">
          {data.items.map((h) => (
            <li key={h.passage_id} className="px-4 py-3">
              <div className="flex flex-wrap items-center gap-1.5 text-[11.5px] text-muted">
                <span className="font-medium text-ink-2">{h.document.title || h.document.id.split(":").pop()}</span>
                <span>· {h.document.company_code ?? "macro"} · {h.document.source_type} · {h.locator} · {h.document.available_at ?? "undated"}</span>
                <Badge tone={statusTone(h.document.firewall_status)}>{h.document.firewall_status}</Badge>
                <Badge tone="muted">{h.document.provenance_tier}</Badge>
                {h.quarantined && <Badge tone="risk">passage quarantined</Badge>}
              </div>
              <p className="mt-1 whitespace-pre-wrap text-[13px] leading-relaxed text-ink">{highlight(h.text, data.terms ?? q.split(/\s+/))}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ContradictionsTab() {
  const { open } = useCitations();
  const { data, error, loading, reload } = useApi<{ items: Contradiction[] }>("/contradictions");
  if (loading) return <LoadingBlock rows={6} />;
  if (error) return <div className="p-4"><ErrorNotice error={error} onRetry={reload} /></div>;
  if (!data?.items.length) return <EmptyState title="No contradictions detected" />;
  return (
    <ul className="divide-y divide-line">
      {data.items.map((c) => (
        <li key={c.id} className="px-4 py-3">
          <div className="text-[12px] text-muted">{c.metric} · {c.period}</div>
          <div className="mt-1.5 grid gap-2 md:grid-cols-2">
            {[c.claim_a, c.claim_b].map((x, i) => x && (
              <button key={i} onClick={() => open(x.id)} className="rounded-md border border-line px-3 py-2 text-left hover:border-teal">
                <div className="flex items-center gap-1.5"><Badge tone={statusTone(x.status)}>{x.status}</Badge><span className="text-[11.5px] text-muted">{x.source_type}</span></div>
                <div className="mt-1 text-[13px] text-ink">{x.statement}</div>
              </button>
            ))}
          </div>
          <div className="mt-1.5 text-[12.5px] text-ink-2">Resolution: {c.resolution}</div>
        </li>
      ))}
    </ul>
  );
}

function DocPassages({ id }: { id: string }) {
  const { data, loading, error } = useApi<Passages>(`/documents/${encodeURIComponent(id)}/passages`);
  if (loading) return <LoadingBlock rows={2} />;
  if (error) return <ErrorNotice error={error} />;
  return (
    <ol className="mt-2 space-y-2">
      {data?.items.map((p) => (
        <li key={p.id} className="rounded-md border border-line bg-subtle px-3 py-2">
          <div className="text-[11px] text-muted">{p.locator}{p.quarantined ? ` · quarantined: ${p.quarantine_reason}` : ""}</div>
          <p className="whitespace-pre-wrap text-[12.5px] leading-relaxed text-ink">{p.text}</p>
        </li>
      ))}
    </ol>
  );
}

function DocumentsTab() {
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const p = new URLSearchParams({ limit: "60" });
  if (type) p.set("source_type", type);
  if (status) p.set("firewall_status", status);
  const { data, error, loading } = useApi<{ total: number; source_types: string[]; items: DocRow[] }>(`/documents?${p}`);
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
        <select aria-label="Source type" value={type} onChange={(e) => setType(e.target.value)} className={input}>
          <option value="">All source types</option>
          {(data?.source_types ?? []).map((t) => <option key={t}>{t}</option>)}
        </select>
        <select aria-label="Firewall status" value={status} onChange={(e) => setStatus(e.target.value)} className={input}>
          <option value="">All statuses</option>
          {["verified", "unverified", "contradicted", "suspicious", "quarantined"].map((s) => <option key={s}>{s}</option>)}
        </select>
        <span className="ml-auto text-[12px] text-muted">{data ? `${data.total} documents` : ""}</span>
      </div>
      <ErrorNotice error={error} />
      {loading ? <LoadingBlock rows={6} /> : (
        <ul className="divide-y divide-line">
          {data?.items.map((d) => (
            <li key={d.id} className="px-4 py-2.5">
              <button className="w-full text-left" onClick={() => setOpenId(openId === d.id ? null : d.id)} aria-expanded={openId === d.id}>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[13px] font-medium text-ink">{d.title || d.id.split(":").pop()}</span>
                  <Badge tone={statusTone(d.firewall_status)}>{d.firewall_status}</Badge>
                  <span className="text-[11.5px] text-muted">{d.company_code ?? "macro"} · {d.source_type} · {d.provenance_tier} · {d.available_at ?? "undated"}</span>
                </div>
                {openId !== d.id && <p className="mt-0.5 line-clamp-2 text-[12.5px] text-ink-2">{d.preview}</p>}
              </button>
              {openId === d.id && <DocPassages id={d.id} />}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function EvidencePage() {
  return (
    <div className="mx-auto max-w-[1280px] space-y-5">
      <PageHeader
        title="Evidence explorer"
        description="Atomic claims extracted from dated documents, each verified against an exact passage and offsets. Search, filter and compare contradicting sources; click any claim to open its source."
      />
      <Section>
        <Tabs.Root defaultValue="claims">
          <Tabs.List aria-label="Evidence views" className="flex overflow-x-auto border-b border-line px-2">
            {[["claims", "Claims"], ["search", "Passage search"], ["contradictions", "Contradictions"], ["documents", "Documents"]].map(([v, l]) => (
              <Tabs.Trigger key={v} value={v} className="border-b-2 border-transparent px-3 py-2.5 text-[13px] text-ink-2 data-[state=active]:border-teal data-[state=active]:font-medium data-[state=active]:text-teal">{l}</Tabs.Trigger>
            ))}
          </Tabs.List>
          <Tabs.Content value="claims"><ClaimsTab /></Tabs.Content>
          <Tabs.Content value="search"><SearchTab /></Tabs.Content>
          <Tabs.Content value="contradictions"><ContradictionsTab /></Tabs.Content>
          <Tabs.Content value="documents"><DocumentsTab /></Tabs.Content>
        </Tabs.Root>
      </Section>
    </div>
  );
}
