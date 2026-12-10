"use client";

import * as Tabs from "@radix-ui/react-tabs";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import clsx from "clsx";
import { ArrowRight, Calculator, Coins, Cpu, Gavel, Microscope, TrendingDown, TrendingUp, Users, type LucideIcon } from "lucide-react";
import { PointList } from "@/components/Citations";
import { Badge, EmptyState, ErrorNotice, KpiCard, LoadingBlock, Notice, PageHeader, Section, inputClass } from "@/components/ui";
import { useWorkspace } from "@/components/WorkspaceProvider";
import { useApi } from "@/lib/hooks";
import { num } from "@/lib/format";
import { useCurrentRunId } from "@/lib/useRun";
import type { AgentOutput } from "@/lib/types";

const ROLES: { id: AgentOutput["role"]; label: string; brief: string; icon: LucideIcon }[] = [
  { id: "bull", label: "Bull", brief: "Strongest evidence-backed case for outperformance.", icon: TrendingUp },
  { id: "bear", label: "Bear", brief: "Strongest evidence-backed case for underperformance.", icon: TrendingDown },
  { id: "quant", label: "Quant", brief: "Reads only computed indicators from price rows.", icon: Calculator },
  { id: "forensic", label: "Forensic", brief: "Audits evidence quality, contradictions and red flags.", icon: Microscope },
  { id: "judge", label: "Judge", brief: "Separate agent: weighs the four, resolves disagreements.", icon: Gavel },
];

const pointsOf = (a: AgentOutput | undefined) => (a?.output ? (a.output.arguments?.length ?? 0) + (a.output.counterarguments?.length ?? 0) + (a.output.thesis?.length ?? 0) : 0);

/** Debate flow: four analysts feed one judge. Every figure is counted from the stored agent outputs. */
function DebateFlow({ pick }: { pick: (r: string) => AgentOutput | undefined }) {
  const judge = pick("judge");
  const accepted = (role: string) => judge?.output?.accepted?.filter((x) => x.role === role).length ?? 0;
  const rejected = (role: string) => judge?.output?.rejected?.filter((x) => x.role === role).length ?? 0;
  return (
    <Section title="Debate flow" icon={Users} aside="points cited · accepted / rejected by the judge">
      <div className="grid gap-4 p-5 xl:grid-cols-[1fr_auto_minmax(260px,0.8fr)] xl:items-center">
        <ul className="grid gap-3 sm:grid-cols-2">
          {ROLES.filter((r) => r.id !== "judge").map((r) => {
            const a = pick(r.id);
            return (
              <li key={r.id} className={clsx("rounded-md border p-3.5", a && !a.valid ? "border-risk/40 bg-risk-soft" : "border-line bg-surface-2")}>
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-2 text-[13.5px] font-semibold text-ink">
                    <r.icon className={clsx("size-4", r.id === "bull" ? "text-good" : r.id === "bear" ? "text-risk" : "text-indigo")} aria-hidden="true" />
                    {r.label}
                  </span>
                  {a ? <Badge tone={a.valid ? "good" : "risk"}>{a.valid ? "valid" : "failed validation"}</Badge> : <Badge tone="muted">no output</Badge>}
                </div>
                <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12.5px] text-muted">
                  <span>
                    <span className="num text-ink">{pointsOf(a)}</span> points
                  </span>
                  <span>
                    <span className="num text-good">{accepted(r.id)}</span> accepted
                  </span>
                  <span>
                    <span className="num text-risk">{rejected(r.id)}</span> rejected
                  </span>
                </div>
              </li>
            );
          })}
        </ul>
        <ArrowRight className="mx-auto hidden size-5 text-faint xl:block" aria-hidden="true" />
        <div className="rounded-md border border-teal/35 bg-teal-soft p-4">
          <div className="flex items-center gap-2 text-[13.5px] font-semibold text-ink">
            <Gavel className="size-4 text-teal" aria-hidden="true" /> Judge
          </div>
          {judge?.output ? (
            <>
              <div className="mt-2 text-[18px] font-semibold capitalize text-ink">{judge.output.direction?.replaceAll("_", " ") ?? "—"}</div>
              <div className="mt-1 text-[12.5px] text-ink-2">
                <span className="num">{judge.output.thesis?.length ?? 0}</span> thesis points · <span className="num">{judge.output.disagreements?.length ?? 0}</span> disagreements resolved ·{" "}
                <span className="num">{judge.output.unresolved_uncertainties?.length ?? 0}</span> left open
              </div>
              <p className="mt-2 text-[11.5px] text-muted">Qualitative lean only; the calibrated probability is computed separately.</p>
            </>
          ) : (
            <p className="mt-2 text-[12.5px] text-muted">No judge output for this company.</p>
          )}
        </div>
      </div>
    </Section>
  );
}

function ModelStatus({ a }: { a: AgentOutput }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-4 py-2 text-[11.5px] text-muted">
      <Badge tone={a.mode === "llm" ? "good" : a.mode === "failed" ? "risk" : "warn"}>{a.mode.replaceAll("_", " ")}</Badge>
      {a.model && <span>{a.provider} · {a.model}</span>}
      <span className="num">{a.input_tokens} in / {a.output_tokens} out tokens</span>
      {a.cost_usd !== null && <span className="num">${a.cost_usd.toFixed(4)}</span>}
      {a.latency_ms ? <span className="num">{a.latency_ms} ms</span> : null}
      {a.cache_hit && <Badge tone="muted">cache hit</Badge>}
      {a.attempts > 1 && <span>{a.attempts} attempts</span>}
      <span>{a.valid ? "schema + evidence validation passed" : "validation failed"}</span>
    </div>
  );
}

function RolePanel({ a }: { a: AgentOutput | undefined }) {
  if (!a) return <EmptyState title="No output for this role" />;
  const o = a.output;
  return (
    <div>
      {!a.valid && (
        <div className="p-4 pb-0">
          <Notice tone="risk">
            This agent failed validation{a.validation_errors.length ? `: ${a.validation_errors.slice(0, 3).join("; ")}` : ""}. A labelled deterministic baseline is
            used instead where available.
          </Notice>
        </div>
      )}
      {o ? (
        a.role === "judge" ? (
          <div className="grid gap-5 p-4 md:grid-cols-2">
            <div>
              <h3 className="mb-1.5 text-[12.5px] font-semibold text-ink">Resolution · {o.direction?.replaceAll("_", " ")}</h3>
              <PointList points={o.thesis} />
            </div>
            <div className="space-y-4">
              <div>
                <h3 className="mb-1.5 text-[12.5px] font-semibold text-ink">Disagreements</h3>
                {o.disagreements?.length ? (
                  <ul className="space-y-1.5 text-[13px]">
                    {o.disagreements.map((d, i) => (
                      <li key={i}>
                        <span className="font-medium">{d.topic}</span> <span className="text-muted">({d.roles.join(" vs ")})</span> — {d.resolution}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[13px] text-muted">None recorded.</p>
                )}
              </div>
              <div>
                <h3 className="mb-1.5 text-[12.5px] font-semibold text-ink">Accepted / rejected points</h3>
                <p className="text-[13px] text-ink-2">
                  {o.accepted?.length ?? 0} accepted · {o.rejected?.length ?? 0} rejected
                  {o.rejected?.length ? `: ${o.rejected.map((r) => `${r.role} #${r.index + 1}${r.reason ? ` (${r.reason})` : ""}`).join(", ")}` : ""}
                </p>
              </div>
              <div>
                <h3 className="mb-1.5 text-[12.5px] font-semibold text-ink">Unresolved uncertainties</h3>
                <ul className="list-disc pl-5 text-[13px] text-ink-2">
                  {(o.unresolved_uncertainties ?? []).map((u, i) => (
                    <li key={i}>{u}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        ) : (
          <div className="grid gap-5 p-4 md:grid-cols-2">
            <div>
              <div className="mb-2 text-[13px] text-ink-2">
                <Badge tone="muted">{o.stance}</Badge> <span className="ml-1">{o.summary}</span>
              </div>
              <h3 className="mb-1.5 text-[12.5px] font-semibold text-ink">Arguments</h3>
              <PointList points={o.arguments} />
            </div>
            <div className="space-y-4">
              <div>
                <h3 className="mb-1.5 text-[12.5px] font-semibold text-ink">Counter-arguments considered</h3>
                <PointList points={o.counterarguments} />
              </div>
              <div>
                <h3 className="mb-1.5 text-[12.5px] font-semibold text-ink">Uncertainties · missing evidence</h3>
                <ul className="list-disc pl-5 text-[13px] text-ink-2">
                  {[...(o.uncertainties ?? []), ...(o.missing_evidence ?? []).map((m) => `Missing: ${m}`)].map((u, i) => (
                    <li key={i}>{u}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        )
      ) : (
        <EmptyState title="No structured output" />
      )}
      <ModelStatus a={a} />
    </div>
  );
}

function CouncilInner() {
  const { ws } = useWorkspace();
  const { runId } = useCurrentRunId();
  const sp = useSearchParams();
  const router = useRouter();
  const companies = ws?.latest_completed_run?.companies ?? [];
  const company = sp.get("company") ?? companies[0] ?? null;
  const ag = useApi<{ agents_mode: string; items: AgentOutput[] }>(runId && company ? `/runs/${runId}/agents?company=${encodeURIComponent(company)}` : null);
  const items = ag.data?.items ?? [];
  const pick = (r: string) => items.filter((a) => a.role === r).sort((x, y) => y.round - x.round)[0];
  const totals = items.reduce((s, a) => ({ tin: s.tin + a.input_tokens, tout: s.tout + a.output_tokens, cost: s.cost + (a.cost_usd ?? 0) }), { tin: 0, tout: 0, cost: 0 });

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Multi-agent research"
        title="Research Council"
        description="Four independent analysts read the same verified evidence bundle; a separate judge resolves their disagreements. Every point must cite allow-listed evidence and copy numbers exactly — validation happens outside the model."
        actions={
          <>
            <label htmlFor="co" className="text-[12.5px] text-muted">
              Company
            </label>
            <select id="co" value={company ?? ""} onChange={(e) => router.replace(`/council?company=${e.target.value}`)} className={inputClass}>
              {companies.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </>
        }
      />
      {ws && !ws.health.llm.configured && (
        <Notice tone="warn">
          No language-model key is configured, so this run used the <strong>labelled deterministic baseline</strong>: rule-based summaries of verified evidence. It is
          not presented as a full multi-agent LLM debate. Set <code>ANTHROPIC_API_KEY</code> to run the real council.
        </Notice>
      )}
      <ErrorNotice error={ag.error} onRetry={ag.reload} />
      {!runId ? (
        <Section>
          <EmptyState title="No completed run">Start a research run on the overview.</EmptyState>
        </Section>
      ) : ag.loading ? (
        <Section>
          <LoadingBlock rows={8} />
        </Section>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard label="Council mode" icon={Cpu} tone={ag.data?.agents_mode === "llm" ? "info" : "warn"} value={ag.data?.agents_mode === "llm" ? "LLM" : ag.data?.agents_mode === "deterministic_baseline" ? "Baseline" : (ag.data?.agents_mode ?? "—").replaceAll("_", " ")} hint={ag.data?.agents_mode === "llm" ? "language-model agents with external validation" : "labelled deterministic baseline (no LLM key)"} />
            <KpiCard label="Agent calls" icon={Users} tone="accent" value={`${items.length}`} hint={`${items.filter((a) => a.valid).length} passed schema + evidence validation`} />
            <KpiCard label="Tokens" icon={Calculator} tone="info" value={num(totals.tin + totals.tout, 0)} hint={`${num(totals.tin, 0)} in · ${num(totals.tout, 0)} out`} />
            <KpiCard label="Cost" icon={Coins} tone="accent" value={`$${totals.cost.toFixed(4)}`} hint={`for ${company}`} />
          </div>
          <DebateFlow pick={pick} />
          <Section>
            <Tabs.Root defaultValue="judge">
              <Tabs.List aria-label="Council roles" className="flex overflow-x-auto border-b border-line px-2">
                {ROLES.map((r) => (
                  <Tabs.Trigger
                    key={r.id}
                    value={r.id}
                    className="inline-flex items-center gap-2 whitespace-nowrap border-b-2 border-transparent px-3.5 py-3 text-[13.5px] text-ink-2 hover:text-ink data-[state=active]:border-teal data-[state=active]:font-medium data-[state=active]:text-teal"
                  >
                    <r.icon className="size-4" aria-hidden="true" />
                    {r.label}
                  </Tabs.Trigger>
                ))}
              </Tabs.List>
              {ROLES.map((r) => (
                <Tabs.Content key={r.id} value={r.id} className="focus:outline-none">
                  <p className="border-b border-line px-5 py-2.5 text-[12.5px] text-muted">{r.brief}</p>
                  <RolePanel a={pick(r.id)} />
                </Tabs.Content>
              ))}
            </Tabs.Root>
          </Section>
        </>
      )}
    </div>
  );
}

export default function CouncilPage() {
  return (
    <Suspense fallback={<LoadingBlock rows={6} />}>
      <CouncilInner />
    </Suspense>
  );
}
