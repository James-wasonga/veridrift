"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { createContext, useCallback, useContext, useState } from "react";
import { useApi } from "@/lib/hooks";
import type { Claim, Citation, Point } from "@/lib/types";
import { Badge, ErrorNotice, LoadingBlock, statusTone } from "./ui";

type Ctx = { open: (claimId: string) => void };
const CitationContext = createContext<Ctx>({ open: () => {} });
export const useCitations = () => useContext(CitationContext);

const CHECK_LABELS: Record<string, string> = {
  passage_exists: "Passage exists",
  same_dataset: "Same dataset",
  quote_matches_offsets: "Quote = passage[start:end]",
  passage_hash_intact: "Passage hash intact",
  not_quarantined: "Passage not quarantined",
  available_by_claim_time: "Available by as-of",
  entity_aligned: "Company matches",
  period_aligned: "Period matches",
  metric_wording_present: "Metric wording present",
  unit_aligned: "Unit matches",
  value_present: "Value present in quote",
};

function Highlighted({ c }: { c: Citation }) {
  const t = c.passage_text ?? "";
  const ok = t.slice(c.char_start, c.char_end) === c.quote;
  if (!ok) return <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-ink-2">{t}</p>;
  return (
    <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-ink-2">
      {t.slice(0, c.char_start)}
      <mark className="evidence">{t.slice(c.char_start, c.char_end)}</mark>
      {t.slice(c.char_end)}
    </p>
  );
}

function ClaimBody({ id, onOpen }: { id: string; onOpen: (id: string) => void }) {
  const { data, error, loading, reload } = useApi<Claim>(`/claims/${encodeURIComponent(id)}`);
  if (loading) return <LoadingBlock rows={5} label="Loading evidence" />;
  if (error) return <div className="p-4"><ErrorNotice error={error} onRetry={reload} /></div>;
  if (!data) return null;
  return (
    <div className="space-y-4 p-4">
      <div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone={statusTone(data.status)}>{data.status}</Badge>
          <Badge tone="muted">{data.metric}</Badge>
          {data.hedged && <Badge tone="warn">hedged wording</Badge>}
          <span className="num text-[11.5px] text-muted">{data.id}</span>
        </div>
        <p className="mt-2 text-[14px] font-medium leading-snug text-ink">{data.statement}</p>
        <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-[12px]">
          <dt className="text-muted">Available at</dt>
          <dd className="num text-ink-2">{data.available_at ?? "—"}</dd>
          <dt className="text-muted">Period</dt>
          <dd className="text-ink-2">{data.period ?? "—"}</dd>
          <dt className="text-muted">Value</dt>
          <dd className="num text-ink-2">{data.value ?? "—"} {data.unit ?? ""}</dd>
          <dt className="text-muted">Entailment</dt>
          <dd className="text-ink-2">{data.entailment}</dd>
        </dl>
      </div>

      {data.formula && (
        <div className="rounded-md border border-line bg-subtle px-3 py-2 text-[12.5px]">
          <div className="font-medium text-ink">Derived claim</div>
          <div className="mt-0.5 text-ink-2">
            Computed with whitelisted formula <code className="num">{data.formula}</code> from:
          </div>
          <ul className="mt-1 space-y-1">
            {(data.inputs ?? []).map((i) => (
              <li key={i.id}>
                <button className="text-left text-teal underline underline-offset-2" onClick={() => onOpen(i.id)}>
                  {i.statement}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {(data.citations ?? []).map((c) => (
        <div key={c.passage_id} className="rounded-md border border-line">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-3 py-2">
            <div className="min-w-0">
              <div className="truncate text-[13px] font-medium text-ink">{c.document.title || c.document.id}</div>
              <div className="text-[11.5px] text-muted">
                {c.document.source_name} · {c.document.source_type} · {c.locator} · available {c.document.available_at ?? "undated"}
              </div>
            </div>
            <div className="flex gap-1">
              <Badge tone={c.verified ? "good" : "risk"}>{c.verified ? "citation verified" : "citation failed"}</Badge>
              <Badge tone="muted">{c.document.provenance_tier}</Badge>
            </div>
          </div>
          <div className="px-3 py-2.5">
            <Highlighted c={c} />
          </div>
          <details className="border-t border-line px-3 py-2 text-[12px]">
            <summary className="cursor-pointer text-muted">Verification checks and passage hash</summary>
            <ul className="mt-2 grid grid-cols-1 gap-1 sm:grid-cols-2">
              {Object.entries(c.checks ?? {}).map(([k, v]) => (
                <li key={k} className="flex items-center gap-1.5">
                  <span className={v ? "text-teal" : "text-risk"}>{v ? "Pass" : "Fail"}</span>
                  <span className="text-ink-2">{CHECK_LABELS[k] ?? k}</span>
                </li>
              ))}
            </ul>
            <div className="num mt-2 break-all text-muted">sha256 {c.passage_hash}</div>
            <div className="num break-all text-muted">offsets {c.char_start}–{c.char_end} · {c.passage_id}</div>
          </details>
        </div>
      ))}
      {!data.formula && (data.citations ?? []).length === 0 && <p className="text-[13px] text-muted">No passage citation stored for this claim.</p>}
      {(data.contradictions ?? []).length > 0 && (
        <div className="rounded-md border border-risk/40 bg-risk-soft px-3 py-2 text-[12.5px] text-risk">
          <div className="font-medium">Contradiction</div>
          {(data.contradictions ?? []).map((x, i) => (
            <div key={i} className="mt-1">
              {x.other_claim ? (
                <button className="text-left underline underline-offset-2" onClick={() => onOpen(x.other_claim!.id)}>
                  {x.other_claim.statement}
                </button>
              ) : null}{" "}
              — {x.resolution}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function CitationProvider({ children }: { children: React.ReactNode }) {
  const [stack, setStack] = useState<string[]>([]);
  const open = useCallback((id: string) => setStack((s) => [...s, id]), []);
  const current = stack[stack.length - 1];
  return (
    <CitationContext.Provider value={{ open }}>
      {children}
      <Dialog.Root open={!!current} onOpenChange={(o) => !o && setStack([])}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-overlay" />
          <Dialog.Content
            className="fixed right-0 top-0 z-50 flex h-full w-full max-w-[560px] flex-col border-l border-line bg-surface focus:outline-none"
            aria-describedby={undefined}
          >
            <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
              <Dialog.Title className="text-[14px] font-semibold text-ink">Source evidence</Dialog.Title>
              <div className="flex gap-1">
                {stack.length > 1 && (
                  <button className="rounded-md px-2 py-1 text-[12.5px] text-teal hover:bg-teal-soft" onClick={() => setStack((s) => s.slice(0, -1))}>
                    Back
                  </button>
                )}
                <Dialog.Close className="rounded-md px-2 py-1 text-[12.5px] text-muted hover:bg-subtle">Close</Dialog.Close>
              </div>
            </div>
            <div className="flex-1 overflow-y-auto">{current && <ClaimBody key={current} id={current} onOpen={open} />}</div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </CitationContext.Provider>
  );
}

/** Numbered citation chips. Every displayed factual point carries at least one. */
export function CiteChips({ ids }: { ids: string[] }) {
  const { open } = useCitations();
  if (!ids?.length) return null;
  return (
    <span className="ml-1 inline-flex flex-wrap gap-0.5 align-baseline">
      {ids.map((id) => (
        <button
          key={id}
          onClick={() => open(id)}
          title={`Open source for ${id}`}
          aria-label={`Open source evidence ${id}`}
          className="num rounded-sm border border-teal/40 bg-teal-soft px-1 text-[10.5px] leading-[16px] text-teal hover:bg-accent hover:text-on-accent"
        >
          {id.startsWith("CLQ") ? "price" : "src"}·{id.slice(4, 8)}
        </button>
      ))}
    </span>
  );
}

export function PointList({ points, empty = "None." }: { points?: Point[]; empty?: string }) {
  if (!points?.length) return <p className="text-[13px] text-muted">{empty}</p>;
  return (
    <ul className="space-y-1.5">
      {points.map((p, i) => (
        <li key={i} className="text-[13px] leading-relaxed text-ink">
          {p.kind === "inference" && <span className="mr-1 text-[11px] font-medium uppercase tracking-wide text-amber">inference</span>}
          {p.text}
          <CiteChips ids={p.claim_ids} />
        </li>
      ))}
    </ul>
  );
}
