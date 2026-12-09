"use client";

import { IndexedLines, SERIES_A } from "@/components/charts";
import { Badge, EmptyState, ErrorNotice, LoadingBlock, Notice, PageHeader, Section, Stat, StatRow, TableScroll } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { num, pct, signedPct } from "@/lib/format";
import { useCurrentRunId } from "@/lib/useRun";
import type { Check, PortfolioView } from "@/lib/types";

const CHECK_LABELS: Record<string, string> = {
  no_negative_positions: "No short positions",
  max_position: "Largest position within cap",
  max_sector: "Every sector within cap",
  min_cash: "Cash at or above minimum",
  gross_exposure: "Gross exposure within budget",
  weights_plus_cash_equal_one: "Weights + cash = 100%",
  no_leverage: "No leverage",
};

export default function PortfolioPage() {
  const { runId } = useCurrentRunId();
  const { data: p, error, loading, reload } = useApi<PortfolioView>(runId ? `/runs/${runId}/portfolio` : null);
  const bt = p?.metrics.backtest;
  const curve = bt?.equity_curve?.map((e) => ({ session: e.session, a: e.portfolio * 100, b: e.benchmark * 100 })) ?? [];
  const checks = p ? Object.entries(p.checks).filter(([k]) => k !== "all_ok") as [string, Check][] : [];
  const sectors = p ? Object.entries(p.metrics.sector_allocation).filter(([, w]) => w > 0).sort((a, b) => b[1] - a[1]) : [];

  return (
    <div className="mx-auto max-w-[1280px] space-y-5">
      <PageHeader
        title="Paper portfolio"
        description="Long-only paper allocation built by the risk governor from committed probabilities. Expected excess return comes from historical outcomes of similar probabilities — not from the probability itself — with an uncertainty penalty and shrinkage covariance."
      />
      <Notice tone="risk">
        <strong>Paper simulation only.</strong> No orders are placed, no brokerage is connected, no real money is involved, and no returns are promised. Historical
        and stress figures are estimates on the frozen dataset, not predictions.
      </Notice>
      <ErrorNotice error={error} onRetry={reload} />
      {!runId ? (
        <Section><EmptyState title="No completed run">Start a research run on the overview.</EmptyState></Section>
      ) : loading ? (
        <LoadingBlock rows={6} />
      ) : !p ? null : (
        <>
          <StatRow>
            <Stat label="Cash" value={pct(p.cash)} hint={`minimum ${pct(p.constraints.min_cash, 0)}`} />
            <Stat label="Holdings" value={p.metrics.holdings} hint={p.method} />
            <Stat label="Expected excess (horizon)" value={signedPct(p.metrics.expected_excess_return_horizon, 2)} hint="historical-outcome proxy, shrunk" />
            <Stat label="Volatility (annualised)" value={pct(p.metrics.volatility_annualised)} />
            <Stat label="Backtest Sharpe" value={bt?.portfolio.sharpe === null || bt?.portfolio.sharpe === undefined ? "N/A" : num(bt.portfolio.sharpe)} hint={bt ? `risk-free ${pct(bt.risk_free_assumption_annual, 0)} (stated assumption)` : undefined} />
            <Stat label="Backtest max drawdown" value={bt ? pct(bt.portfolio.max_drawdown) : "N/A"} tone={bt && bt.portfolio.max_drawdown > (p.constraints.drawdown_alert ?? 0.15) ? "risk" : undefined} hint={`alert at ${pct(p.constraints.drawdown_alert, 0)}`} />
          </StatRow>

          <div className="grid gap-5 lg:grid-cols-[1fr_380px]">
            <Section title="Holdings" aside={`as of ${p.as_of}`}>
              {!p.holdings.length ? (
                <EmptyState title="Holding 100% cash">{(p.explanation.notes ?? []).join(" ") || "No position had a positive risk-adjusted expected excess return."}</EmptyState>
              ) : (
                <TableScroll label="Holdings">
                  <table className="data">
                    <thead><tr><th>Company</th><th>Sector</th><th className="num">Weight</th><th className="num">Expected excess</th><th className="num">Risk share</th></tr></thead>
                    <tbody>
                      {p.holdings.map((h) => (
                        <tr key={h.company_code}>
                          <td className="font-medium">{h.company_code}</td>
                          <td className="text-ink-2">{h.sector}</td>
                          <td className="num">{pct(h.weight, 2)}</td>
                          <td className="num">{signedPct(h.expected_excess, 2)}</td>
                          <td className="num">{pct(h.risk_contribution)}</td>
                        </tr>
                      ))}
                      <tr><td className="font-medium">Cash</td><td /><td className="num">{pct(p.cash, 2)}</td><td /><td /></tr>
                    </tbody>
                  </table>
                </TableScroll>
              )}
            </Section>
            <div className="space-y-5">
              <Section title="Constraint checks" aside={<Badge tone={(p.checks.all_ok as boolean) ? "good" : "risk"}>{(p.checks.all_ok as boolean) ? "all pass" : "violation"}</Badge>}>
                <ul className="divide-y divide-line">
                  {checks.map(([k, c]) => (
                    <li key={k} className="flex items-center justify-between gap-2 px-4 py-1.5 text-[12.5px]">
                      <span className="text-ink-2">{CHECK_LABELS[k] ?? k}</span>
                      <span className="num flex items-center gap-1.5">
                        <span className="text-muted">{pct(c.value, 1)} / {pct(c.limit, 0)}</span>
                        <Badge tone={c.ok ? "good" : "risk"}>{c.ok ? "pass" : "fail"}</Badge>
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="border-t border-line px-4 py-2 text-[11.5px] text-muted">Checked by an independent validator after optimisation; on failure the governor holds cash.</p>
              </Section>
              <Section title="Sector allocation">
                {!sectors.length ? <EmptyState title="No sector exposure" /> : (
                  <ul className="space-y-1.5 p-4">
                    {sectors.map(([s, w]) => (
                      <li key={s} className="text-[12.5px]">
                        <div className="flex justify-between"><span className="text-ink-2">{s}</span><span className="num">{pct(w)} <span className="text-muted">/ cap {pct(s === "UNKNOWN" ? p.constraints.unknown_sector_max : p.constraints.max_sector, 0)}</span></span></div>
                        <div className="mt-0.5 h-1.5 rounded-full bg-subtle"><div className="h-1.5 rounded-full" style={{ width: `${Math.min(100, (w / p.constraints.max_sector) * 100)}%`, background: SERIES_A }} /></div>
                      </li>
                    ))}
                  </ul>
                )}
              </Section>
            </div>
          </div>

          <Section title="Walk-forward paper backtest" aside={bt ? `${bt.start} → ${bt.end} · ${bt.rebalances} rebalances` : undefined}>
            {!bt?.available ? <EmptyState title="Not enough history for a backtest" /> : (
              <div className="grid gap-4 p-4 lg:grid-cols-[1fr_300px]">
                <IndexedLines data={curve} aLabel="Paper portfolio (after costs)" bLabel="Benchmark (fully invested)" />
                <div className="space-y-2 text-[12.5px] text-ink-2">
                  <table className="data">
                    <thead><tr><th /><th className="num">Portfolio</th><th className="num">Benchmark</th></tr></thead>
                    <tbody>
                      <tr><td>Total return</td><td className="num">{signedPct(bt.portfolio.total_return)}</td><td className="num">{signedPct(bt.benchmark.total_return)}</td></tr>
                      <tr><td>Sharpe</td><td className="num">{bt.portfolio.sharpe === null ? "N/A" : num(bt.portfolio.sharpe)}</td><td className="num">{bt.benchmark.sharpe === null ? "N/A" : num(bt.benchmark.sharpe)}</td></tr>
                      <tr><td>Max drawdown</td><td className="num">{pct(bt.portfolio.max_drawdown)}</td><td className="num">{pct(bt.benchmark.max_drawdown)}</td></tr>
                      <tr><td>Average cash</td><td className="num">{pct(bt.portfolio.average_cash)}</td><td className="num">0%</td></tr>
                    </tbody>
                  </table>
                  <p className="text-[11.5px] leading-relaxed text-muted">{bt.execution}. Signals: {bt.signal_source}. Costs {bt.transaction_cost_bps} bps per unit turnover. Sharpe = annualised mean daily excess return ÷ daily standard deviation. {bt.note}</p>
                  {bt.drawdown_events.length > 0 && <p className="text-[11.5px] text-amber">Drawdown alerts: {bt.drawdown_events.map((e) => `${e.session} (${pct(e.drawdown)}): ${e.action}`).join("; ")}</p>}
                </div>
              </div>
            )}
          </Section>

          <Section title="Stress tests" aside="estimated losses under explicit assumptions">
            <TableScroll label="Stress tests">
              <table className="data">
                <thead><tr><th>Scenario</th><th>Assumption</th><th className="num">Exposure</th><th className="num">Estimated return</th></tr></thead>
                <tbody>
                  {p.metrics.stress_tests.map((s) => (
                    <tr key={s.name}><td className="font-medium">{s.name}</td><td className="text-[12px] text-ink-2">{s.assumption}</td><td className="num">{pct(s.exposure)}</td><td className="num text-risk">{signedPct(s.estimated_portfolio_return, 2)}</td></tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
            <p className="border-t border-line px-4 py-2 text-[11.5px] text-muted">Stress results are not actual or expected future returns.</p>
          </Section>

          <Section title="Method">
            <ul className="space-y-1 p-4 text-[12.5px] text-ink-2">
              <li>{String(p.explanation.method ?? "")}</li>
              <li>Uncertainty penalty: {String(p.explanation.uncertainty_penalty ?? "")}</li>
              <li>Covariance: {String(p.explanation.covariance ?? "")}</li>
              {p.explanation.unknown_sector && <li>{p.explanation.unknown_sector}</li>}
              {(p.explanation.notes ?? []).map((n, i) => <li key={i}>{n}</li>)}
              <li>Constraints: position ≤ {pct(p.constraints.max_position, 0)}, sector ≤ {pct(p.constraints.max_sector, 0)}, cash ≥ {pct(p.constraints.min_cash, 0)}, drawdown alert {pct(p.constraints.drawdown_alert, 0)}, costs {p.constraints.transaction_cost_bps} bps.</li>
            </ul>
          </Section>
        </>
      )}
    </div>
  );
}
