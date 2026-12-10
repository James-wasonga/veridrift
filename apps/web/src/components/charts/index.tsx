"use client";

// Charts use the validated two-series palette from lib/prefs.ts (dataviz validator: all checks pass on the dark
// #111C2E and light #FFFFFF card surfaces). Series A = company / portfolio (solid), series B = benchmark
// (dashed, the secondary encoding). One y-axis only; two series are indexed to a common base.
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { chartPalette, useTheme } from "@/lib/prefs";

function usePalette() {
  const [theme] = useTheme();
  return chartPalette(theme);
}

export function ChartLegend({ items }: { items: { label: string; color: string; dashed?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-x-5 gap-y-1 text-[12.5px] text-ink-2">
      {items.map((i) => (
        <span key={i.label} className="inline-flex items-center gap-2">
          <svg width="20" height="8" aria-hidden="true">
            <line x1="1" y1="4" x2="19" y2="4" stroke={i.color} strokeWidth="2.5" strokeDasharray={i.dashed ? "4 3" : undefined} strokeLinecap="round" />
          </svg>
          {i.label}
        </span>
      ))}
    </div>
  );
}

function tooltipStyle(p: ReturnType<typeof chartPalette>) {
  return {
    contentStyle: { fontSize: 12, borderRadius: 8, border: `1px solid ${p.tooltipBorder}`, background: p.tooltipBg, color: p.ink, boxShadow: "0 8px 24px -12px rgba(0,0,0,.4)" },
    labelStyle: { color: p.axis, marginBottom: 4 },
    itemStyle: { color: p.ink, padding: 0 },
  };
}

/** Two series indexed to 100 at the first common session (one axis — no dual scales). */
export function IndexedLines({ data, aLabel, bLabel, height = 260 }: { data: { session: string; a: number | null; b: number | null }[]; aLabel: string; bLabel?: string; height?: number }) {
  const p = usePalette();
  const axis = { fontSize: 11, fill: p.axis };
  return (
    <figure aria-label={`${aLabel}${bLabel ? ` versus ${bLabel}` : ""}, indexed to 100`}>
      <ChartLegend items={[{ label: aLabel, color: p.a }, ...(bLabel ? [{ label: bLabel, color: p.b, dashed: true }] : [])]} />
      <div style={{ height }} className="mt-3">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={p.grid} vertical={false} />
            <XAxis dataKey="session" tick={axis} tickLine={false} axisLine={{ stroke: p.grid }} minTickGap={56} />
            <YAxis tick={axis} tickLine={false} axisLine={false} width={44} domain={["auto", "auto"]} />
            <Tooltip {...tooltipStyle(p)} cursor={{ stroke: p.axis, strokeDasharray: "3 3" }} formatter={(v) => (typeof v === "number" ? v.toFixed(1) : String(v))} />
            <Line type="linear" dataKey="a" name={aLabel} stroke={p.a} strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: p.tooltipBg }} isAnimationActive={false} connectNulls />
            {bLabel && <Line type="linear" dataKey="b" name={bLabel} stroke={p.b} strokeWidth={2} strokeDasharray="5 4" dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: p.tooltipBg }} isAnimationActive={false} connectNulls />}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

/**
 * Paper portfolio vs benchmark equity curve (stored as growth of 1.0, shown as an index starting at 100). Portfolio = solid line with a light area,
 * benchmark = dashed. Values come straight from the stored walk-forward backtest.
 */
export function PerformanceChart({ data, height = 300, aLabel = "Paper portfolio (after costs)", bLabel = "Benchmark" }: { data: { session: string; portfolio: number; benchmark: number }[]; height?: number; aLabel?: string; bLabel?: string }) {
  const p = usePalette();
  const axis = { fontSize: 11, fill: p.axis };
  // The backtest stores growth of 1.0; display as an index starting at 100.
  const rows = data.map((d) => ({ session: d.session, portfolio: d.portfolio * 100, benchmark: d.benchmark * 100 }));
  return (
    <figure aria-label={`${aLabel} versus ${bLabel}, both indexed to 100 at the first session`}>
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id="vd-area" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={p.a} stopOpacity={0.22} />
                <stop offset="100%" stopColor={p.a} stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke={p.grid} vertical={false} />
            <XAxis dataKey="session" tick={axis} tickLine={false} axisLine={{ stroke: p.grid }} minTickGap={64} />
            <YAxis tick={axis} tickLine={false} axisLine={false} width={40} domain={["auto", "auto"]} label={{ value: "Index (start = 100)", angle: -90, position: "insideLeft", offset: 12, fontSize: 11, fill: p.axis, style: { textAnchor: "middle" } }} />
            <ReferenceLine y={100} stroke={p.axis} strokeOpacity={0.35} />
            <Tooltip {...tooltipStyle(p)} cursor={{ stroke: p.axis, strokeDasharray: "3 3" }} formatter={(v, n) => [typeof v === "number" ? v.toFixed(1) : String(v), n === "portfolio" ? aLabel : bLabel]} />
            <Area type="linear" dataKey="portfolio" stroke={p.a} strokeWidth={2.25} fill="url(#vd-area)" activeDot={{ r: 4, strokeWidth: 2, stroke: p.tooltipBg }} isAnimationActive={false} />
            <Area type="linear" dataKey="benchmark" stroke={p.b} strokeWidth={2} strokeDasharray="5 4" fill="transparent" activeDot={{ r: 4, strokeWidth: 2, stroke: p.tooltipBg }} isAnimationActive={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

export function usePerformanceLegend(aLabel = "Paper portfolio (after costs)", bLabel = "Benchmark") {
  const p = usePalette();
  return <ChartLegend items={[{ label: aLabel, color: p.a }, { label: bLabel, color: p.b, dashed: true }]} />;
}

/** Histogram of committed probabilities (single series, no legend). */
export function ProbabilityHistogram({ values, height = 180 }: { values: number[]; height?: number }) {
  const p = usePalette();
  const axis = { fontSize: 11, fill: p.axis };
  const bins = Array.from({ length: 10 }, (_, i) => ({ bin: `${i * 10}%`, range: `${i * 10}–${i * 10 + 10}%`, count: 0 }));
  values.forEach((v) => {
    const i = Math.min(9, Math.max(0, Math.floor(v * 10)));
    bins[i].count += 1;
  });
  return (
    <div style={{ height }} role="img" aria-label={`Histogram of ${values.length} committed probabilities in 10-point bins`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={bins} margin={{ top: 6, right: 8, bottom: 0, left: 0 }} barCategoryGap={2}>
          <CartesianGrid stroke={p.grid} vertical={false} />
          <XAxis dataKey="bin" tick={axis} tickLine={false} axisLine={{ stroke: p.grid }} interval={1} />
          <YAxis allowDecimals={false} tick={axis} tickLine={false} axisLine={false} width={28} />
          <Tooltip {...tooltipStyle(p)} cursor={{ fill: p.cursor }} labelFormatter={(_l, pl) => `Probability ${pl?.[0]?.payload?.range ?? ""}`} formatter={(v) => [String(v), "companies"]} />
          <Bar dataKey="count" fill={p.a} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Reliability diagram: mean predicted vs observed frequency, with perfect-calibration diagonal. */
export function ReliabilityChart({ model, baseline, height = 280 }: { model: { mean_predicted: number; observed_rate: number; count: number }[]; baseline?: { mean_predicted: number; observed_rate: number; count: number }[]; height?: number }) {
  const p = usePalette();
  const axis = { fontSize: 11, fill: p.axis };
  return (
    <figure aria-label="Reliability diagram: mean predicted probability against observed outcome rate">
      <ChartLegend items={[{ label: "Selected model", color: p.a }, ...(baseline ? [{ label: "Base-rate baseline", color: p.b, dashed: true }] : [])]} />
      <div style={{ height }} className="mt-3">
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 6, right: 12, bottom: 18, left: 0 }}>
            <CartesianGrid stroke={p.grid} />
            <XAxis type="number" dataKey="mean_predicted" domain={[0, 1]} tick={axis} tickLine={false} axisLine={{ stroke: p.grid }} name="Mean predicted" label={{ value: "Mean predicted probability", position: "insideBottom", offset: -10, fontSize: 11, fill: p.axis }} />
            <YAxis type="number" dataKey="observed_rate" domain={[0, 1]} tick={axis} tickLine={false} axisLine={false} width={36} name="Observed" />
            <ZAxis type="number" dataKey="count" range={[40, 220]} name="Samples" />
            <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke={p.diag} strokeDasharray="3 3" ifOverflow="extendDomain" />
            <Tooltip {...tooltipStyle(p)} formatter={(v, n) => [typeof v === "number" ? (n === "Samples" ? String(v) : v.toFixed(3)) : String(v), String(n)]} />
            <Scatter data={model} fill={p.a} line={{ stroke: p.a, strokeWidth: 2 }} isAnimationActive={false} name="Selected model" />
            {baseline && <Scatter data={baseline} fill={p.b} line={{ stroke: p.b, strokeWidth: 2, strokeDasharray: "5 4" }} shape="square" isAnimationActive={false} name="Base rate" />}
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
