"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import clsx from "clsx";
import { useWorkspace } from "./WorkspaceProvider";
import { shortHash } from "@/lib/format";

const NAV: { group: string; items: { href: string; label: string }[] }[] = [
  {
    group: "Research",
    items: [
      { href: "/", label: "Overview" },
      { href: "/companies", label: "Companies" },
      { href: "/council", label: "Research council" },
      { href: "/evidence", label: "Evidence explorer" },
    ],
  },
  {
    group: "Defence",
    items: [
      { href: "/firewall", label: "Signal firewall" },
      { href: "/shock-lab", label: "Shock lab" },
    ],
  },
  {
    group: "Outcomes",
    items: [
      { href: "/portfolio", label: "Paper portfolio" },
      { href: "/evaluation", label: "Evaluation & ledger" },
      { href: "/data", label: "Dataset & ingestion" },
    ],
  },
  { group: "Guide", items: [{ href: "/learn", label: "Beginner mode" }] },
];

function isActive(path: string, href: string) {
  return href === "/" ? path === "/" : path === href || path.startsWith(href + "/");
}

function NavList({ path, onNavigate }: { path: string; onNavigate?: () => void }) {
  return (
    <nav aria-label="Primary" className="flex flex-col gap-5">
      {NAV.map((g) => (
        <div key={g.group}>
          <div className="px-3 pb-1.5 text-[11px] font-medium uppercase tracking-[0.08em] text-muted">{g.group}</div>
          <ul className="flex flex-col">
            {g.items.map((it) => {
              const active = isActive(path, it.href);
              return (
                <li key={it.href}>
                  <Link
                    href={it.href}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    className={clsx(
                      "block rounded-md px-3 py-1.5 text-[13.5px] transition-colors",
                      active ? "bg-teal-soft font-medium text-teal" : "text-ink-2 hover:bg-subtle hover:text-ink",
                    )}
                  >
                    {it.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function CurrentNav({ onNavigate }: { onNavigate?: () => void }) {
  const path = usePathname();
  return <NavList path={path} onNavigate={onNavigate} />;
}

function Nav({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <Suspense fallback={<NavList path="" onNavigate={onNavigate} />}>
      <CurrentNav onNavigate={onNavigate} />
    </Suspense>
  );
}

function DatasetBadge() {
  const { ws, connection } = useWorkspace();
  if (connection === "offline") return <span className="text-[12px] text-risk">API unreachable</span>;
  if (connection === "error") return <span className="text-[12px] text-risk">API error</span>;
  if (!ws) return <span className="skeleton inline-block h-4 w-48" aria-label="Loading dataset" />;
  if (!ws.dataset) return <span className="text-[12px] text-amber">No dataset imported</span>;
  const d = ws.dataset;
  return (
    <span className="flex min-w-0 items-center gap-2 text-[12px] text-ink-2">
      <span
        className={clsx(
          "shrink-0 rounded-sm border px-1.5 py-px text-[11px] font-medium uppercase tracking-wide",
          d.namespace === "official" ? "border-teal/40 text-teal" : "border-amber/50 bg-amber-soft text-amber",
        )}
        title={d.namespace === "synthetic" ? "Synthetic test fixture — not official market data" : "Official organiser dataset"}
      >
        {d.namespace === "synthetic" ? "Synthetic fixture" : "Official"}
      </span>
      <span className="truncate">
        {d.name} · cutoff <span className="num font-medium text-ink">{d.cutoff}</span>
        <span className="hidden lg:inline"> · {shortHash(d.hash)}</span>
      </span>
    </span>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <div className="flex min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:bg-surface focus:px-3 focus:py-2">
        Skip to content
      </a>
      <aside className="sticky top-0 hidden h-screen w-[220px] shrink-0 flex-col border-r border-line bg-surface md:flex">
        <div className="border-b border-line px-4 py-3.5">
          <Link href="/" className="block">
            <div className="text-[15px] font-semibold tracking-tight text-ink">Veridrift</div>
            <div className="text-[11.5px] text-muted">Markets move. Evidence leads.</div>
          </Link>
        </div>
        <div className="flex-1 overflow-y-auto px-2 py-4">
          <Nav />
        </div>
        <div className="border-t border-line px-4 py-3 text-[11px] leading-snug text-muted">
          Paper simulation only. Educational research — not investment advice.
        </div>
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 md:hidden" role="dialog" aria-modal="true" aria-label="Navigation">
          <button className="absolute inset-0 bg-overlay" aria-label="Close navigation" onClick={() => setOpen(false)} />
          <div className="absolute left-0 top-0 h-full w-[260px] overflow-y-auto border-r border-line bg-surface px-2 py-4">
            <div className="mb-4 flex items-center justify-between px-3">
              <span className="text-[15px] font-semibold">Veridrift</span>
              <button onClick={() => setOpen(false)} className="rounded-md px-2 py-1 text-[13px] text-muted hover:bg-subtle">
                Close
              </button>
            </div>
            <Nav onNavigate={() => setOpen(false)} />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-12 items-center gap-3 border-b border-line bg-canvas/95 px-4 backdrop-blur-[2px] md:px-6">
          <button
            className="rounded-md border border-line bg-surface px-2.5 py-1 text-[13px] md:hidden"
            onClick={() => setOpen(true)}
            aria-expanded={open}
            aria-label="Open navigation"
          >
            Menu
          </button>
          <div className="min-w-0 flex-1">
            <DatasetBadge />
          </div>
          <span className="shrink-0 rounded-sm border border-risk/30 bg-risk-soft px-2 py-px text-[11px] font-medium uppercase tracking-wide text-risk">
            Paper only
          </span>
        </header>
        <main id="main" className="flex-1 px-4 py-6 md:px-8">
          {children}
        </main>
        <footer className="border-t border-line px-4 py-3 text-[11.5px] leading-relaxed text-muted md:px-8">
          <strong className="font-medium text-ink-2">Risk disclosure.</strong> Educational research on anonymised historical data. Paper
          simulation only — no real trades, brokerage connections or money. Not investment advice. Probabilities are estimates that can be
          wrong; past and simulated performance does not guarantee future results.
        </footer>
      </div>
    </div>
  );
}
