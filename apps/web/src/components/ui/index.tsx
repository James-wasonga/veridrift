"use client";

import clsx from "clsx";
import * as RadixTooltip from "@radix-ui/react-tooltip";
import { Check, CircleAlert, Copy, Info, LoaderCircle, RefreshCw, TriangleAlert, WifiOff, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { isUnreachable, type ApiError } from "@/lib/api";

/* ------------------------------------------------------------------ page structure */

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
  meta,
}: {
  eyebrow?: string;
  title: string;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  meta?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && <div className="mb-1.5 text-[11.5px] font-semibold uppercase tracking-[0.14em] text-teal">{eyebrow}</div>}
        <h1 className="text-[26px] font-semibold leading-tight tracking-tight text-ink md:text-[28px]">{title}</h1>
        {description && <p className="mt-1.5 max-w-3xl text-[14px] leading-relaxed text-muted">{description}</p>}
        {meta && <div className="mt-2.5 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[12.5px] text-muted">{meta}</div>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

/** Card: the standard panel. `title` + optional icon, `aside` (muted, right) and `actions`. */
export function Section({
  title,
  icon: Icon,
  aside,
  actions,
  children,
  className,
  bodyClassName,
  id,
}: {
  title?: React.ReactNode;
  icon?: LucideIcon;
  aside?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  id?: string;
}) {
  return (
    <section id={id} className={clsx("min-w-0 rounded-lg border border-line bg-surface shadow-card", className)}>
      {(title || aside || actions) && (
        <div className="flex min-h-[52px] flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-line px-5 py-3">
          {title && (
            <h2 className="flex min-w-0 items-center gap-2 text-[15px] font-semibold tracking-tight text-ink">
              {Icon && <Icon className="size-4 shrink-0 text-teal" aria-hidden="true" />}
              <span className="min-w-0">{title}</span>
            </h2>
          )}
          <div className="flex items-center gap-3">
            {aside && <div className="text-[12.5px] text-muted">{aside}</div>}
            {actions}
          </div>
        </div>
      )}
      <div className={bodyClassName}>{children}</div>
    </section>
  );
}
export const Card = Section;

/* ------------------------------------------------------------------ controls */

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
  icon?: LucideIcon;
  loading?: boolean;
};

export function Button({ variant = "primary", size = "md", icon: Icon, loading, className, children, disabled, ...props }: ButtonProps) {
  return (
    <button
      {...props}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={clsx(
        "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md border font-medium transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" && "h-8 px-3 text-[12.5px]",
        size === "md" && "h-9 px-4 text-[13.5px]",
        size === "lg" && "h-10 px-5 text-[14px]",
        variant === "primary" && "border-accent bg-accent text-on-accent hover:border-accent-hover hover:bg-accent-hover",
        variant === "secondary" && "border-line-strong bg-surface text-ink hover:bg-subtle",
        variant === "ghost" && "border-transparent bg-transparent text-teal hover:bg-teal-soft",
        variant === "danger" && "border-risk/50 bg-transparent text-risk hover:bg-risk-soft",
        className,
      )}
    >
      {loading ? <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> : Icon ? <Icon className="size-4" aria-hidden="true" /> : null}
      {children}
    </button>
  );
}

export const inputClass =
  "h-9 rounded-md border border-line-strong bg-surface-2 px-3 text-[13.5px] text-ink placeholder:text-faint transition-colors hover:border-faint focus:border-teal focus:outline-none";

/* ------------------------------------------------------------------ status */

const TONES = {
  neutral: "border-line-strong text-ink-2 bg-surface-2",
  good: "border-good/35 text-good bg-good-soft",
  accent: "border-teal/35 text-teal bg-teal-soft",
  info: "border-indigo/35 text-indigo bg-indigo-soft",
  warn: "border-amber/40 text-amber bg-amber-soft",
  risk: "border-risk/40 text-risk bg-risk-soft",
  muted: "border-line text-muted bg-subtle",
} as const;
export type Tone = keyof typeof TONES;

export const toneText: Record<Tone, string> = {
  neutral: "text-ink",
  good: "text-good",
  accent: "text-teal",
  info: "text-indigo",
  warn: "text-amber",
  risk: "text-risk",
  muted: "text-muted",
};

export function Badge({ tone = "neutral", children, title, dot }: { tone?: Tone; children: React.ReactNode; title?: string; dot?: boolean }) {
  return (
    <span title={title} className={clsx("inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2 py-0.5 text-[11.5px] font-medium leading-4", TONES[tone])}>
      {dot && <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />}
      {children}
    </span>
  );
}

export const statusTone = (s: string | null | undefined): Tone => {
  switch (s) {
    case "verified":
    case "supported":
    case "completed":
    case "accepted":
    case "pass":
    case "ok":
      return "good";
    case "unverified":
    case "uncertain":
    case "pending":
    case "running":
    case "queued":
    case "pending_verification":
    case "hypothetical":
      return "warn";
    case "quarantined":
    case "suspicious":
    case "contradicted":
    case "rejected":
    case "failed":
    case "fail":
      return "risk";
    default:
      return "neutral";
  }
};

/** Human label for backend status codes (keeps the exact term, replaces underscores). */
export const statusLabel = (s: string | null | undefined) => (s ? s.replaceAll("_", " ") : "—");

export function StatusDot({ tone, pulse, label }: { tone: Tone; pulse?: boolean; label?: string }) {
  const bg = { neutral: "bg-faint", good: "bg-good", accent: "bg-teal", info: "bg-indigo", warn: "bg-amber", risk: "bg-risk", muted: "bg-faint" }[tone];
  return (
    <span className="relative inline-flex size-2 shrink-0" role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      {pulse && <span className={clsx("absolute inline-flex size-full animate-ping rounded-full opacity-60", bg)} />}
      <span className={clsx("relative inline-flex size-2 rounded-full", bg)} />
    </span>
  );
}

/* ------------------------------------------------------------------ metrics */

/** Monospace only for genuinely numeric values (numbers, %, signs); words keep the interface face. */
const looksNumeric = (v: React.ReactNode) => typeof v === "number" || (typeof v === "string" && /^[\s\d.,%+\-−–/x×:]+$/.test(v));

/** KPI card: label, large value, icon, short context. `value === null` renders an explicit unavailable state. */
export function KpiCard({
  label,
  value,
  icon: Icon,
  hint,
  tone = "accent",
  footer,
}: {
  label: string;
  value: React.ReactNode | null;
  icon: LucideIcon;
  hint?: React.ReactNode;
  tone?: Tone;
  footer?: React.ReactNode;
}) {
  const iconBg = { neutral: "bg-subtle text-ink-2", good: "bg-good-soft text-good", accent: "bg-teal-soft text-teal", info: "bg-indigo-soft text-indigo", warn: "bg-amber-soft text-amber", risk: "bg-risk-soft text-risk", muted: "bg-subtle text-muted" }[tone];
  return (
    <div className="flex min-w-0 flex-col rounded-lg border border-line bg-surface p-5 shadow-card">
      <div className="flex items-start justify-between gap-3">
        <div className="text-[12.5px] font-medium text-muted">{label}</div>
        <span className={clsx("grid size-9 shrink-0 place-items-center rounded-md", iconBg)}>
          <Icon className="size-[18px]" aria-hidden="true" />
        </span>
      </div>
      <div className={clsx(looksNumeric(value) && "num", "-mt-1 text-[30px] font-semibold leading-none tracking-tight", value === null ? "text-faint" : toneText[tone] === "text-teal" ? "text-ink" : toneText[tone])}>
        {value === null ? <span className="text-[15px] font-medium">Unavailable</span> : value}
      </div>
      {hint && <div className="mt-2.5 text-[12.5px] leading-snug text-muted">{hint}</div>}
      {footer && <div className="mt-auto pt-3">{footer}</div>}
    </div>
  );
}

/** Compact metric used inside cards and on secondary pages. */
export function Stat({ label, value, hint, tone }: { label: string; value: React.ReactNode; hint?: React.ReactNode; tone?: Tone }) {
  return (
    <div className="min-w-0 px-5 py-4">
      <div className="text-[12px] font-medium text-muted">{label}</div>
      <div className={clsx("mt-1 text-[22px] font-semibold leading-tight tracking-tight", looksNumeric(value) && "num", tone ? toneText[tone] : "text-ink")}>{value}</div>
      {hint && <div className="mt-1 text-[12px] leading-snug text-muted">{hint}</div>}
    </div>
  );
}

export function StatRow({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-2 overflow-hidden rounded-lg border border-line bg-surface shadow-card sm:grid-cols-3 xl:flex [&>*]:flex-1 [&>*]:border-line xl:[&>*:not(:first-child)]:border-l max-xl:[&>*]:border-b">
      {children}
    </div>
  );
}

/** Probability as a bar + value. Bar is drawn on a 0–100% scale with a 50% reference tick. */
export function ProbabilityBar({ value, low, high, className }: { value: number | null; low?: number | null; high?: number | null; className?: string }) {
  if (value === null || value === undefined) return <span className="num text-faint">—</span>;
  const pctv = Math.max(0, Math.min(1, value)) * 100;
  return (
    <div className={clsx("flex items-center gap-3", className)}>
      <div className="relative h-1.5 w-28 shrink-0 rounded-full bg-subtle" aria-hidden="true">
        {low != null && high != null && (
          <div className="absolute top-0 h-full rounded-full bg-teal/25" style={{ left: `${low * 100}%`, width: `${Math.max(0.5, (high - low) * 100)}%` }} />
        )}
        <div className="absolute left-0 top-0 h-full rounded-full bg-chart-a" style={{ width: `${pctv}%` }} />
        <div className="absolute -top-0.5 left-1/2 h-2.5 w-px bg-faint" />
      </div>
      <span className="num w-12 text-right font-medium text-ink">{pctv.toFixed(1)}%</span>
    </div>
  );
}

/** A labelled horizontal meter for counts / shares that genuinely have a denominator. */
export function Meter({ label, value, total, tone = "accent", detail }: { label: React.ReactNode; value: number; total: number; tone?: Tone; detail?: React.ReactNode }) {
  const share = total > 0 ? value / total : 0;
  const fill = { neutral: "bg-faint", good: "bg-good", accent: "bg-teal", info: "bg-indigo", warn: "bg-amber", risk: "bg-risk", muted: "bg-faint" }[tone];
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3 text-[12.5px]">
        <span className="text-ink-2">{label}</span>
        <span className="num text-ink">
          {value}
          <span className="text-muted">/{total}</span>
        </span>
      </div>
      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-subtle" role="meter" aria-valuemin={0} aria-valuemax={total} aria-valuenow={value} aria-label={typeof label === "string" ? label : undefined}>
        <div className={clsx("h-full rounded-full transition-[width] duration-500", fill)} style={{ width: `${share * 100}%` }} />
      </div>
      {detail && <div className="mt-1 text-[11.5px] text-muted">{detail}</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ feedback states */

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx("skeleton", className)} aria-hidden="true" />;
}

export function LoadingBlock({ rows = 4, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div className="space-y-2.5 p-5" role="status" aria-label={label}>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className={clsx("h-4", i % 3 === 2 ? "w-2/3" : "w-full")} />
      ))}
    </div>
  );
}

export function EmptyState({ title, children, action, icon: Icon }: { title: string; children?: React.ReactNode; action?: React.ReactNode; icon?: LucideIcon }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      {Icon && (
        <span className="mb-3 grid size-11 place-items-center rounded-lg border border-line bg-surface-2 text-muted">
          <Icon className="size-5" aria-hidden="true" />
        </span>
      )}
      <div className="text-[15px] font-semibold text-ink">{title}</div>
      {children && <div className="mx-auto mt-1.5 max-w-md text-[13.5px] leading-relaxed text-muted">{children}</div>}
      {action && <div className="mt-4 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  );
}

export function ErrorNotice({ error, onRetry }: { error: ApiError | Error | null; onRetry?: () => void }) {
  if (!error) return null;
  const offline = isUnreachable(error as ApiError);
  const status = (error as ApiError).status;
  const denied = status === 401 || status === 403;
  const Icon = offline ? WifiOff : CircleAlert;
  return (
    <div role="alert" className="flex items-start gap-3 rounded-lg border border-risk/40 bg-risk-soft px-4 py-3 text-[13.5px]">
      <Icon className="mt-0.5 size-4 shrink-0 text-risk" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <div className="font-medium text-risk">{offline ? "Research service offline" : status === 401 ? "Access key required" : status === 403 ? "Admin access required" : "Request failed"}</div>
        <div className="mt-0.5 text-ink-2">{error.message}</div>
      </div>
      {denied && (
        <Button size="sm" variant="secondary" onClick={() => window.dispatchEvent(new Event("veridrift:open-access"))}>
          Enter access key
        </Button>
      )}
      {onRetry && (
        <Button size="sm" variant="secondary" icon={RefreshCw} onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}

export function Notice({ tone = "neutral", children, title }: { tone?: Tone; children: React.ReactNode; title?: string }) {
  const Icon = tone === "risk" || tone === "warn" ? TriangleAlert : tone === "good" ? Check : Info;
  return (
    <div className={clsx("flex items-start gap-3 rounded-lg border px-4 py-3 text-[13.5px] leading-relaxed", TONES[tone])}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0 text-ink-2 [&_strong]:text-ink">
        {title && <div className={clsx("font-semibold", toneText[tone])}>{title}</div>}
        {children}
      </div>
    </div>
  );
}

export function ProgressBar({ value, label }: { value: number; label?: string }) {
  const v = Math.max(0, Math.min(1, value));
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-subtle" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(v * 100)} aria-label={label ?? "Progress"}>
      <div className="h-full rounded-full bg-teal transition-[width] duration-500" style={{ width: `${v * 100}%` }} />
    </div>
  );
}

export function TableScroll({ children, label }: { children: React.ReactNode; label: string }) {
  return (
    <div className="overflow-x-auto" role="region" aria-label={label} tabIndex={0}>
      {children}
    </div>
  );
}

/* ------------------------------------------------------------------ utilities */

export function Tip({ content, children, side = "top" }: { content: React.ReactNode; children: React.ReactNode; side?: "top" | "right" | "bottom" | "left" }) {
  return (
    <RadixTooltip.Root delayDuration={200}>
      <RadixTooltip.Trigger asChild>{children}</RadixTooltip.Trigger>
      <RadixTooltip.Portal>
        <RadixTooltip.Content side={side} sideOffset={6} className="z-[60] max-w-xs rounded-md border border-line-strong bg-raised px-2.5 py-1.5 text-[12px] leading-snug text-ink shadow-card">
          {content}
        </RadixTooltip.Content>
      </RadixTooltip.Portal>
    </RadixTooltip.Root>
  );
}

export function CopyButton({ value, label = "Copy" }: { value: string; label?: string }) {
  const [done, setDone] = useState(false);
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setDone(true);
      setTimeout(() => setDone(false), 1500);
    } catch {
      setDone(false);
    }
  }
  return (
    <button
      type="button"
      onClick={copy}
      aria-label={done ? "Copied" : label}
      title={done ? "Copied" : label}
      className="inline-grid size-6 shrink-0 place-items-center rounded text-muted transition-colors hover:bg-subtle hover:text-ink"
    >
      {done ? <Check className="size-3.5 text-good" aria-hidden="true" /> : <Copy className="size-3.5" aria-hidden="true" />}
    </button>
  );
}

/** Hash / identifier: monospace, truncated, expandable on click, with copy. */
export function HashText({ value, chars = 12, className }: { value: string | null | undefined; chars?: number; className?: string }) {
  const [open, setOpen] = useState(false);
  if (!value) return <span className="num text-faint">—</span>;
  const short = value.length > chars + 2 ? `${value.slice(0, chars)}…` : value;
  return (
    <span className={clsx("inline-flex min-w-0 max-w-full items-center gap-1", className)}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        title={open ? "Collapse" : value}
        className={clsx("num min-w-0 text-left text-[12px] text-ink-2 hover:text-ink", open ? "break-all" : "truncate")}
      >
        {open ? value : short}
      </button>
      <CopyButton value={value} label="Copy value" />
    </span>
  );
}
