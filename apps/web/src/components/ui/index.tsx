"use client";

import clsx from "clsx";
import type { ApiError } from "@/lib/api";

export function PageHeader({ title, description, actions }: { title: string; description?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 border-b border-line pb-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1 className="text-[20px] font-semibold tracking-tight text-ink">{title}</h1>
        {description && <p className="mt-1 max-w-3xl text-[13.5px] leading-relaxed text-muted">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Section({ title, aside, children, className }: { title?: string; aside?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={clsx("rounded-lg border border-line bg-surface", className)}>
      {(title || aside) && (
        <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
          {title && <h2 className="text-[13.5px] font-semibold text-ink">{title}</h2>}
          {aside && <div className="text-[12px] text-muted">{aside}</div>}
        </div>
      )}
      <div>{children}</div>
    </section>
  );
}

export function Button({
  variant = "primary",
  size = "md",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "ghost" | "danger"; size?: "sm" | "md" }) {
  return (
    <button
      {...props}
      className={clsx(
        "inline-flex items-center justify-center gap-1.5 rounded-md border font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "px-2.5 py-1 text-[12.5px]" : "px-3.5 py-1.5 text-[13.5px]",
        variant === "primary" && "border-teal bg-teal text-white hover:bg-[#125a53]",
        variant === "secondary" && "border-line-strong bg-surface text-ink hover:bg-subtle",
        variant === "ghost" && "border-transparent bg-transparent text-teal hover:bg-teal-soft",
        variant === "danger" && "border-risk bg-surface text-risk hover:bg-risk-soft",
        className,
      )}
    />
  );
}

const TONES = {
  neutral: "border-line-strong text-ink-2 bg-surface",
  good: "border-teal/40 text-teal bg-teal-soft",
  warn: "border-amber/40 text-amber bg-amber-soft",
  risk: "border-risk/40 text-risk bg-risk-soft",
  muted: "border-line text-muted bg-subtle",
} as const;
export type Tone = keyof typeof TONES;

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: React.ReactNode; title?: string }) {
  return (
    <span title={title} className={clsx("inline-flex items-center whitespace-nowrap rounded-sm border px-1.5 py-px text-[11px] font-medium", TONES[tone])}>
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

export function Stat({ label, value, hint, tone }: { label: string; value: React.ReactNode; hint?: React.ReactNode; tone?: Tone }) {
  return (
    <div className="min-w-0 px-4 py-3">
      <div className="text-[11.5px] text-muted">{label}</div>
      <div className={clsx("num mt-0.5 text-[19px] font-semibold tracking-tight", tone === "risk" ? "text-risk" : tone === "warn" ? "text-amber" : tone === "good" ? "text-teal" : "text-ink")}>
        {value}
      </div>
      {hint && <div className="mt-0.5 text-[11.5px] leading-snug text-muted">{hint}</div>}
    </div>
  );
}

export function StatRow({ children }: { children: React.ReactNode }) {
  return <div className="grid grid-cols-2 divide-line rounded-lg border border-line bg-surface sm:grid-cols-3 lg:flex lg:divide-x [&>*]:flex-1">{children}</div>;
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx("skeleton", className)} aria-hidden="true" />;
}

export function LoadingBlock({ rows = 4, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div className="space-y-2 p-4" role="status" aria-label={label}>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-4 w-full" />
      ))}
    </div>
  );
}

export function EmptyState({ title, children, action }: { title: string; children?: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="px-6 py-10 text-center">
      <div className="text-[14px] font-medium text-ink">{title}</div>
      {children && <div className="mx-auto mt-1 max-w-md text-[13px] leading-relaxed text-muted">{children}</div>}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

export function ErrorNotice({ error, onRetry }: { error: ApiError | Error | null; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <div role="alert" className="flex items-start justify-between gap-3 rounded-md border border-risk/40 bg-risk-soft px-3 py-2 text-[13px] text-risk">
      <span>{error.message}</span>
      {onRetry && (
        <button className="shrink-0 underline underline-offset-2" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function Notice({ tone = "neutral", children }: { tone?: Tone; children: React.ReactNode }) {
  return <div className={clsx("rounded-md border px-3 py-2 text-[13px] leading-relaxed", TONES[tone])}>{children}</div>;
}

export function ProgressBar({ value, label }: { value: number; label?: string }) {
  const v = Math.max(0, Math.min(1, value));
  return (
    <div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-subtle" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(v * 100)} aria-label={label ?? "Progress"}>
        <div className="h-full bg-teal transition-[width] duration-500" style={{ width: `${v * 100}%` }} />
      </div>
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
