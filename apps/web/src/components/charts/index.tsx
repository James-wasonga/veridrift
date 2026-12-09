"use client";

// Charts follow the validated two-series palette (dataviz validator: all checks pass, light + dark):
// series A (company / portfolio) #00876f, series B (benchmark) #7357a6. Benchmark also dashed = secondary encoding.
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";

export const SERIES_A = "#00876f";
export const SERIES_B = "#7357a6";
const GRID = "#e6eae5";
const AXIS = { fontSize: 11, fill: "#5f6f6c" };

function Legend({ items }: { items: { label: string; color: string; dashed?: boolean }[] }) {
  return (
    <div className="flex flex-wrap gap-4 px-1 pb-2 text-[12px] text-ink-2">
      {items.map((i) => (
        <span key={i.label} className="inline-flex items-center gap-1.5">
          <svg width="18" height="8" aria-hidden="true">
            <line x1="1" y1="4" x2="17" y2="4" stroke={i.color} strokeWidth="2" strokeDasharray={i.dashed ? "4 3" : undefined} strokeLinecap="round" />
          </svg>
          {i.label}
        </span>
      ))}
    </div>
  );
}

const tooltipStyle = { fontSize: 12, borderRadius: 6, border: "1px solid #dde3de", boxShadow: "none" };

/** Two series indexed to 100 at the first common session (one axis — no dual scales). */
export function IndexedLines({ data, aLabel, bLabel, height = 260 }: { data: { session: string; a: number | null; b: number | null }[]; aLabel: string; bLabel?: string; height?: number }) {
  return (
    <figure>
      <Legend items={[{ label: aLabel, color: SERIES_A }, ...(bLabel ? [{ label: bLabel, color: SERIES_B, dashed: true }] : [])]} />
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 6, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={GRID} vertical={false} />
            <XAxis dataKey="session" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} minTickGap={48} />
            <YAxis tick={AXIS} tickLine={false} axisLine={false} width={44} domain={["auto", "auto"]} />
            <Tooltip contentStyle={tooltipStyle} formatter={(v) => (typeof v === "number" ? v.toFixed(1) : String(v))} />
            <Line type="linear" dataKey="a" name={aLabel} stroke={SERIES_A} strokeWidth={2} dot={false} isAnimationActive={false} connectNulls />
            {bLabel && <Line type="linear" dataKey="b" name={bLabel} stroke={SERIES_B} strokeWidth={2} strokeDasharray="5 4" dot={false} isAnimationActive={false} connectNulls />}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

/** Histogram of committed probabilities (single series, no legend). */
export function ProbabilityHistogram({ values, height = 180 }: { values: number[]; height?: number }) {
  const bins = Array.from({ length: 10 }, (_, i) => ({ bin: `${i * 10}%`, range: `${i * 10}–${i * 10 + 10}%`, count: 0 }));
  values.forEach((v) => {
    const i = Math.min(9, Math.max(0, Math.floor(v * 10)));
    bins[i].count += 1;
  });
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={bins} margin={{ top: 6, right: 8, bottom: 0, left: 0 }} barCategoryGap={2}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="bin" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} interval={1} />
          <YAxis allowDecimals={false} tick={AXIS} tickLine={false} axisLine={false} width={28} />
          <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "#f1f4f0" }} labelFormatter={(_l, p) => `Probability ${p?.[0]?.payload?.range ?? ""}`} formatter={(v) => [String(v), "companies"]} />
          <Bar dataKey="count" fill={SERIES_A} radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Reliability diagram: mean predicted vs observed frequency, with perfect-calibration diagonal. */
export function ReliabilityChart({ model, baseline, height = 280 }: { model: { mean_predicted: number; observed_rate: number; count: number }[]; baseline?: { mean_predicted: number; observed_rate: number; count: number }[]; height?: number }) {
  return (
    <figure>
      <Legend items={[{ label: "Selected model", color: SERIES_A }, ...(baseline ? [{ label: "Base-rate baseline", color: SERIES_B, dashed: true }] : [])]} />
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 6, right: 12, bottom: 18, left: 0 }}>
            <CartesianGrid stroke={GRID} />
            <XAxis type="number" dataKey="mean_predicted" domain={[0, 1]} tick={AXIS} tickLine={false} name="Mean predicted" label={{ value: "Mean predicted probability", position: "insideBottom", offset: -10, fontSize: 11, fill: "#5f6f6c" }} />
            <YAxis type="number" dataKey="observed_rate" domain={[0, 1]} tick={AXIS} tickLine={false} width={36} name="Observed" />
            <ZAxis type="number" dataKey="count" range={[40, 220]} name="Samples" />
            <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke="#9aa7a3" strokeDasharray="3 3" ifOverflow="extendDomain" />
            <Tooltip contentStyle={tooltipStyle} formatter={(v, n) => [typeof v === "number" ? (n === "Samples" ? String(v) : v.toFixed(3)) : String(v), String(n)]} />
            <Scatter data={model} fill={SERIES_A} line={{ stroke: SERIES_A, strokeWidth: 2 }} isAnimationActive={false} name="Selected model" />
            {baseline && <Scatter data={baseline} fill={SERIES_B} line={{ stroke: SERIES_B, strokeWidth: 2, strokeDasharray: "5 4" }} shape="square" isAnimationActive={false} name="Base rate" />}
          </ScatterChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
