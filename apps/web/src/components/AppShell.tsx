"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useState } from "react";
import clsx from "clsx";
import * as Dialog from "@radix-ui/react-dialog";
import * as RadixTooltip from "@radix-ui/react-tooltip";
import {
  Briefcase,
  Building2,
  Cpu,
  Database,
  FileSearch,
  Gavel,
  GraduationCap,
  LayoutDashboard,
  Menu,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  ScrollText,
  ShieldCheck,
  ShieldHalf,
  Sun,
  X,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { useWorkspace } from "./WorkspaceProvider";
import { AccessKeyControl } from "./AccessKey";
import { StatusDot, Tip } from "./ui";
import { useSidebarCollapsed, useTheme } from "@/lib/prefs";

type NavItem = { href: string; label: string; icon: LucideIcon };
const NAV: { group: string; items: NavItem[] }[] = [
  {
    group: "Research",
    items: [
      { href: "/", label: "Overview", icon: LayoutDashboard },
      { href: "/companies", label: "Companies", icon: Building2 },
      { href: "/council", label: "Research Council", icon: Gavel },
      { href: "/evidence", label: "Evidence Explorer", icon: FileSearch },
    ],
  },
  {
    group: "Defence",
    items: [
      { href: "/firewall", label: "Signal Firewall", icon: ShieldCheck },
      { href: "/shock-lab", label: "Shock Lab", icon: Zap },
    ],
  },
  {
    group: "Outcomes",
    items: [
      { href: "/portfolio", label: "Paper Portfolio", icon: Briefcase },
      { href: "/evaluation", label: "Evaluation & Ledger", icon: ScrollText },
      { href: "/data", label: "Dataset & Ingestion", icon: Database },
    ],
  },
  { group: "Guide", items: [{ href: "/learn", label: "Beginner Mode", icon: GraduationCap }] },
];

function isActive(path: string, href: string) {
  return href === "/" ? path === "/" : path === href || path.startsWith(href + "/");
}

/** Geometric V: two offset arms (teal, highlight teal) meeting at a verified point. */
export function Logo({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="shrink-0">
      <rect x="0.5" y="0.5" width="31" height="31" rx="8" fill="#0f2a33" stroke="#1d4b53" />
      <path d="M7 8.5h4.6l4.4 10.6L20.4 8.5H25L18.1 24h-4.2L7 8.5Z" fill="#14b8a6" />
      <path d="M16 19.1 20.4 8.5H25L18.1 24h-2.1v-4.9Z" fill="#2dd4bf" />
      <circle cx="16" cy="6.5" r="1.6" fill="#818cf8" />
    </svg>
  );
}

function NavList({ path, collapsed, onNavigate }: { path: string; collapsed: boolean; onNavigate?: () => void }) {
  return (
    <nav aria-label="Primary" className="flex flex-col gap-5">
      {NAV.map((g) => (
        <div key={g.group}>
          <div className="vd-expanded-only px-3 pb-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-side-faint">{g.group}</div>
          <div className="vd-collapsed-only mx-3 mb-2 h-px bg-side-line" aria-hidden="true" />
          <ul className="flex flex-col gap-0.5">
            {g.items.map((it) => {
              const active = isActive(path, it.href);
              const Icon = it.icon;
              const link = (
                <Link
                  href={it.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  aria-label={collapsed ? it.label : undefined}
                  className={clsx(
                    "group relative flex h-9 items-center gap-3 rounded-md px-3 text-[13.5px] font-medium transition-colors duration-150",
                    active ? "bg-[#14b8a6]/12 text-[#2dd4bf]" : "text-side-muted hover:bg-side-hover hover:text-side-ink",
                  )}
                >
                  {active && <span className="absolute left-0 top-1.5 h-6 w-[3px] rounded-r bg-[#2dd4bf]" aria-hidden="true" />}
                  <Icon className={clsx("size-[18px] shrink-0", active ? "text-[#2dd4bf]" : "text-side-faint group-hover:text-side-ink")} aria-hidden="true" />
                  <span className="vd-expanded-only truncate">{it.label}</span>
                </Link>
              );
              return (
                <li key={it.href}>
                  {collapsed ? (
                    <Tip content={it.label} side="right">
                      {link}
                    </Tip>
                  ) : (
                    link
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function CurrentNav({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  const path = usePathname();
  return <NavList path={path} collapsed={collapsed} onNavigate={onNavigate} />;
}

function Nav({ collapsed = false, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  return (
    <Suspense fallback={<NavList path="" collapsed={collapsed} onNavigate={onNavigate} />}>
      <CurrentNav collapsed={collapsed} onNavigate={onNavigate} />
    </Suspense>
  );
}

function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className="flex min-w-0 items-center gap-3 rounded-md" aria-label="Veridrift — Overview">
      <Logo />
      {!compact && (
        <span className="vd-expanded-only min-w-0">
          <span className="block text-[16px] font-semibold tracking-tight text-white">Veridrift</span>
          <span className="block truncate text-[11.5px] text-side-muted">Markets move. Evidence leads.</span>
        </span>
      )}
    </Link>
  );
}

/* ------------------------------------------------------------------ top bar */

function ConnectionStatus() {
  const { connection, reload } = useWorkspace();
  const map = {
    connecting: { tone: "warn" as const, label: "Connecting", detail: "Contacting the research API…" },
    online: { tone: "good" as const, label: "API online", detail: "Research API reachable and healthy." },
    offline: { tone: "risk" as const, label: "API offline", detail: "The research API is not reachable. Locally, start the backend (port 8000); then retry." },
    error: { tone: "risk" as const, label: "API error", detail: "The research API answered with an error." },
  }[connection];
  return (
    <Tip content={`${map.detail} Click to re-check.`} side="bottom">
      <button
        type="button"
        onClick={reload}
        className="inline-flex h-8 shrink-0 items-center gap-2 rounded-md border border-line bg-surface-2 px-2.5 text-[12.5px] font-medium text-ink-2 hover:bg-subtle"
        aria-label={`${map.label}. ${map.detail} Click to re-check.`}
      >
        <StatusDot tone={map.tone} pulse={connection === "online"} />
        {map.label}
      </button>
    </Tip>
  );
}

function EngineStatus() {
  const { ws } = useWorkspace();
  if (!ws) return null;
  const llm = ws.health.llm;
  const label = llm.configured ? `LLM council · ${llm.model}` : "Deterministic council";
  const detail = llm.configured
    ? `Research council agents call ${llm.provider} (${llm.model}). Forecast probabilities never come from the language model.`
    : "No LLM key configured: Bull, Bear, Quant, Forensic and Judge run as a clearly labelled deterministic baseline built from verified claims.";
  return (
    <Tip content={detail} side="bottom">
      <span tabIndex={0} className="hidden h-8 shrink-0 items-center gap-2 rounded-md border border-line bg-surface-2 px-2.5 text-[12.5px] font-medium text-ink-2 xl:inline-flex">
        <Cpu className={clsx("size-3.5", llm.configured ? "text-indigo" : "text-muted")} aria-hidden="true" />
        {label}
      </span>
    </Tip>
  );
}

function DatasetStatus() {
  const { ws, connection } = useWorkspace();
  if (connection !== "online" || !ws) return null;
  if (!ws.dataset)
    return (
      <Link href="/data" className="hidden h-8 shrink-0 items-center gap-2 rounded-md border border-amber/40 bg-amber-soft px-2.5 text-[12.5px] font-medium text-amber md:inline-flex">
        <Database className="size-3.5" aria-hidden="true" />
        No dataset — import one
      </Link>
    );
  const d = ws.dataset;
  const synthetic = d.namespace === "synthetic";
  return (
    <Tip content={`${synthetic ? "Labelled synthetic test fixture (fictional SYN-* companies) — not official market data." : "Official organiser dataset."} ${d.name}`} side="bottom">
      <span tabIndex={0} className="hidden h-8 min-w-0 items-center gap-2 rounded-md border border-line bg-surface-2 px-2.5 text-[12.5px] text-ink-2 md:inline-flex">
        <span className={clsx("rounded px-1.5 py-px text-[10.5px] font-semibold uppercase tracking-wide", synthetic ? "bg-amber-soft text-amber" : "bg-teal-soft text-teal")}>
          {synthetic ? "Synthetic fixture" : "Official"}
        </span>
        <span className="truncate">
          cutoff <span className="num text-ink">{d.cutoff}</span>
        </span>
      </span>
    </Tip>
  );
}

function ThemeToggle() {
  const [theme, setTheme] = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  return (
    <Tip content={`Switch to ${next} theme`} side="bottom">
      <button
        type="button"
        onClick={() => setTheme(next)}
        aria-label={`Switch to ${next} theme`}
        className="grid size-8 shrink-0 place-items-center rounded-md border border-line bg-surface-2 text-ink-2 hover:bg-subtle hover:text-ink"
      >
        {theme === "dark" ? <Sun className="size-4" aria-hidden="true" /> : <Moon className="size-4" aria-hidden="true" />}
      </button>
    </Tip>
  );
}

/* ------------------------------------------------------------------ shell */

export function AppShell({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useSidebarCollapsed();

  return (
    <RadixTooltip.Provider delayDuration={200}>
      <div className="flex min-h-screen">
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[70] focus:rounded-md focus:bg-surface focus:px-3 focus:py-2 focus:text-ink">
          Skip to content
        </a>

        {/* Desktop sidebar (lg+). Width follows html[data-sidebar] so it never flashes. */}
        <aside className="vd-sidebar sticky top-0 hidden h-screen w-[248px] shrink-0 flex-col border-r border-side-line bg-sidebar transition-[width] duration-200 lg:flex" aria-label="Sidebar">
          <div className="flex h-16 items-center border-b border-side-line px-4">
            <Brand />
          </div>
          <div className="flex-1 overflow-y-auto overflow-x-hidden px-3 py-5">
            <Nav collapsed={collapsed} />
          </div>
          <div className="border-t border-side-line p-3">
            <div className="vd-expanded-only mb-3 flex gap-2.5 rounded-md border border-side-line bg-[#0c1322] p-3 text-[11.5px] leading-snug text-side-muted">
              <ShieldHalf className="mt-0.5 size-4 shrink-0 text-[#fbbf24]" aria-hidden="true" />
              <span>Paper simulation only. Educational research — not investment advice.</span>
            </div>
            <button
              type="button"
              onClick={() => setCollapsed(!collapsed)}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-expanded={!collapsed}
              className="flex h-9 w-full items-center gap-3 rounded-md px-3 text-[13px] text-side-muted hover:bg-side-hover hover:text-side-ink"
            >
              {collapsed ? <PanelLeftOpen className="size-[18px] shrink-0" aria-hidden="true" /> : <PanelLeftClose className="size-[18px] shrink-0" aria-hidden="true" />}
              <span className="vd-expanded-only">Collapse sidebar</span>
            </button>
          </div>
        </aside>

        {/* Mobile / tablet navigation drawer (accessible dialog: focus trap, Escape, labelled) */}
        <Dialog.Root open={open} onOpenChange={setOpen}>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-overlay lg:hidden" />
            <Dialog.Content className="fixed left-0 top-0 z-50 flex h-full w-[280px] max-w-[85vw] flex-col bg-sidebar focus:outline-none lg:hidden" aria-describedby={undefined}>
              <div className="flex h-16 items-center justify-between border-b border-side-line px-4">
                <Dialog.Title className="sr-only">Navigation</Dialog.Title>
                <Brand />
                <Dialog.Close className="grid size-8 place-items-center rounded-md text-side-muted hover:bg-side-hover hover:text-side-ink" aria-label="Close navigation">
                  <X className="size-4" aria-hidden="true" />
                </Dialog.Close>
              </div>
              <div className="flex-1 overflow-y-auto px-3 py-5">
                <Nav onNavigate={() => setOpen(false)} />
              </div>
              <div className="border-t border-side-line p-4 text-[11.5px] leading-snug text-side-muted">Paper simulation only. Educational research — not investment advice.</div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex h-16 items-center gap-2 border-b border-line bg-canvas/90 px-4 backdrop-blur-sm md:gap-3 md:px-6 lg:px-8">
            <button
              type="button"
              className="grid size-9 shrink-0 place-items-center rounded-md border border-line bg-surface-2 text-ink lg:hidden"
              onClick={() => setOpen(true)}
              aria-expanded={open}
              aria-label="Open navigation"
            >
              <Menu className="size-4" aria-hidden="true" />
            </button>
            <div className="hidden sm:block lg:hidden">
              <Brand compact />
            </div>
            <div className="flex min-w-0 flex-1 items-center gap-2">
              <ConnectionStatus />
              <EngineStatus />
              <DatasetStatus />
            </div>
            <Tip content="Paper simulation only: no real trades, brokerage connections or money." side="bottom">
              <span tabIndex={0} className="inline-flex h-7 shrink-0 items-center rounded-md border border-amber/50 bg-amber-soft px-2.5 text-[11.5px] font-bold uppercase tracking-[0.08em] text-amber">
                Paper only
              </span>
            </Tip>
            <AccessKeyControl />
            <ThemeToggle />
          </header>

          <main id="main" className="mx-auto w-full max-w-[1760px] flex-1 px-4 py-6 md:px-6 md:py-7 lg:px-8">
            {children}
          </main>

          <footer className="border-t border-line px-4 py-4 text-[12px] leading-relaxed text-muted md:px-6 lg:px-8">
            <strong className="font-semibold text-ink-2">Risk disclosure.</strong> Educational research on anonymised historical data. Paper simulation
            only — no real trades, brokerage connections or money. Not investment advice. Probabilities are estimates that can be wrong; past and
            simulated performance does not guarantee future results.
          </footer>
        </div>
      </div>
    </RadixTooltip.Provider>
  );
}
