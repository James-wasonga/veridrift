import type { Claim } from "./types";

type Lang = "en" | "hi";

const HI_METRIC: Record<string, string> = {
  revenue: "परिचालन से राजस्व",
  revenue_growth_yoy: "राजस्व वृद्धि (साल-दर-साल)",
  net_profit: "शुद्ध लाभ",
  ebitda_margin: "EBITDA मार्जिन",
  debt_to_equity: "ऋण-इक्विटी अनुपात",
  revenue_growth_guidance: "राजस्व वृद्धि मार्गदर्शन",
  policy_rate_change: "नीतिगत रेपो दर में बदलाव",
  policy_repo_rate: "नीतिगत रेपो दर",
  cpi_inflation: "CPI महँगाई",
  order_value: "ऑर्डर मूल्य",
  buyback_amount: "बायबैक राशि",
  dividend_per_share: "प्रति शेयर लाभांश",
  "quant:mom_5": "5 सत्रों में भाव परिवर्तन",
  "quant:mom_20": "20 सत्रों में भाव परिवर्तन",
  "quant:mom_60": "60 सत्रों में भाव परिवर्तन",
  "quant:vol_20": "20 सत्रों की दैनिक अस्थिरता",
  "quant:dd_60": "60 सत्रों के उच्च स्तर से दूरी",
};
const HI_EVENT: Record<string, string> = {
  order_win: "ऑर्डर मिलने की सूचना", buyback: "बायबैक की सूचना", rating_upgrade: "रेटिंग अपग्रेड", rating_downgrade: "रेटिंग डाउनग्रेड",
  regulatory_action: "नियामक कार्रवाई", allegation_fraud: "धोखाधड़ी का आरोप", default: "भुगतान में चूक", delisting: "डीलिस्टिंग",
  auditor_resignation: "ऑडिटर का इस्तीफ़ा", operational_disruption: "परिचालन में बाधा", management_exit: "प्रबंधन से इस्तीफ़ा",
};

export function fmtValue(v: number, unit: string | null, lang: Lang): string {
  const n = v.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  switch (unit) {
    case "INR_crore": return lang === "hi" ? `₹${n} करोड़` : `₹${n} crore`;
    case "pct": return `${n}%`;
    case "bps": return lang === "hi" ? `${n} बेसिस पॉइंट` : `${n} bps`;
    case "x": return lang === "hi" ? `${n} गुना` : `${n}x`;
    case "INR": return `₹${n}`;
    default: return n;
  }
}

/** Hindi sentence built from the SAME verified claim fields: numbers, period, company and citation are preserved. */
export function hindiStatement(c: Claim): string {
  const who = c.company_code ?? "मैक्रो";
  if (c.metric.startsWith("event:")) return `${who}: ${HI_EVENT[c.metric.slice(6)] ?? c.metric.slice(6)}${c.period ? ` (${c.period})` : ""}`;
  const label = HI_METRIC[c.metric] ?? c.metric;
  if (c.value === null) return `${who} — ${label}`;
  return `${who} — ${label}${c.period ? ` (${c.period})` : ""}: ${fmtValue(Number(c.value.toFixed(2)), c.unit, "hi")}${c.formula ? " (गणना से प्राप्त)" : ""}`;
}

