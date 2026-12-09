"use client";

import { useEffect, useState } from "react";
import { CiteChips } from "@/components/Citations";
import { Button, EmptyState, LoadingBlock, Notice, PageHeader, Section } from "@/components/ui";
import { useWorkspace } from "@/components/WorkspaceProvider";
import { useApi } from "@/lib/hooks";
import { useCurrentRunId } from "@/lib/useRun";
import type { Claim, ForecastList } from "@/lib/types";
import { hindiStatement } from "@/lib/hindi";

type Lang = "en" | "hi";

const TERMS: { en: [string, string]; hi: [string, string] }[] = [
  { en: ["Probability", "Our estimate of how likely it is that the company's price beats the benchmark over the next 20 trading sessions. 60% means: in many similar situations, about 6 in 10 would beat it — it can still fail."], hi: ["संभावना (Probability)", "हमारा अनुमान कि अगले 20 कारोबारी सत्रों में कंपनी का भाव बेंचमार्क से बेहतर करेगा। 60% का अर्थ है: ऐसी कई स्थितियों में लगभग 10 में से 6 बार बेहतर — फिर भी यह गलत हो सकता है।"] },
  { en: ["Uncertainty band", "How much the estimate moves when we re-train on resampled history. A wide band means the evidence is thin."], hi: ["अनिश्चितता का दायरा", "जब इतिहास को दोबारा सैंपल करके मॉडल फिर से बनाया जाता है, तो अनुमान कितना बदलता है। चौड़ा दायरा = कमज़ोर सबूत।"] },
  { en: ["Calibration", "A calibrated 70% should come true about 70% of the time. We check this on past data the model never trained on."], hi: ["कैलिब्रेशन", "सही कैलिब्रेटेड 70% लगभग 70% बार सच होना चाहिए। इसे हम ऐसे पुराने डेटा पर जाँचते हैं जिस पर मॉडल ने सीखा नहीं।"] },
  { en: ["Benchmark", "The yardstick the company is compared with — here the dataset's market index (or a labelled equal-weight proxy if none is provided)."], hi: ["बेंचमार्क", "वह पैमाना जिससे कंपनी की तुलना होती है — यहाँ डेटासेट का बाज़ार सूचकांक (या न होने पर स्पष्ट रूप से चिह्नित समान-भार प्रॉक्सी)।"] },
  { en: ["Diversification", "Spreading money across companies and sectors so one bad surprise cannot sink everything. The paper portfolio caps each company at 10% and each sector at 25%."], hi: ["विविधीकरण", "पैसा कई कंपनियों और क्षेत्रों में बाँटना ताकि एक बुरी खबर सब कुछ न डुबो दे। पेपर पोर्टफोलियो में हर कंपनी की सीमा 10% और हर क्षेत्र की 25% है।"] },
  { en: ["Cash buffer", "Money deliberately kept aside (at least 10%). When the evidence is weak, the governor keeps more in cash rather than guessing."], hi: ["नकद बफ़र", "जानबूझकर अलग रखा गया पैसा (कम से कम 10%)। जब सबूत कमज़ोर हों, तो अनुमान लगाने के बजाय ज़्यादा नकद रखा जाता है।"] },
  { en: ["Drawdown", "The fall from a previous peak. A 15% drawdown triggers de-risking at the next rebalance — it is an alert, not a guaranteed stop."], hi: ["ड्रॉडाउन", "पिछले शिखर से गिरावट। 15% ड्रॉडाउन पर अगली पुनर्संतुलन तिथि पर जोखिम घटाया जाता है — यह चेतावनी है, नुकसान की गारंटीशुदा सीमा नहीं।"] },
  { en: ["Verified evidence", "A fact counts only if its exact sentence is found in a dated source available before the as-of date. Rumours, hype and suspicious posts never change forecasts."], hi: ["सत्यापित सबूत", "कोई तथ्य तभी गिना जाता है जब उसका सटीक वाक्य किसी दिनांकित स्रोत में मिले जो तय तिथि से पहले उपलब्ध था। अफ़वाहें, प्रचार और संदिग्ध पोस्ट पूर्वानुमान नहीं बदलते।"] },
  { en: ["Risks", "Prices can fall. Models can be wrong. Past and simulated results do not guarantee future results. This is a paper simulation for learning — not investment advice."], hi: ["जोखिम", "भाव गिर सकते हैं। मॉडल गलत हो सकते हैं। पिछले या सिम्युलेटेड नतीजे भविष्य की गारंटी नहीं हैं। यह सीखने के लिए पेपर सिमुलेशन है — निवेश सलाह नहीं।"] },
];

function ClaimLine({ id, lang }: { id: string; lang: Lang }) {
  const { data } = useApi<Claim>(`/claims/${encodeURIComponent(id)}`);
  if (!data) return <li className="skeleton h-4 w-3/4" />;
  return (
    <li className="text-[13px] leading-relaxed text-ink">
      {lang === "hi" ? hindiStatement(data) : data.statement}
      <CiteChips ids={[id]} />
    </li>
  );
}

function speak(text: string, lang: Lang) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = lang === "hi" ? "hi-IN" : "en-IN";
  window.speechSynthesis.speak(u);
}

export default function LearnPage() {
  const { ws } = useWorkspace();
  const { runId } = useCurrentRunId();
  const [lang, setLang] = useState<Lang>("en");
  const [canSpeak, setCanSpeak] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setCanSpeak(typeof window !== "undefined" && "speechSynthesis" in window), 0);
    return () => clearTimeout(t);
  }, []);
  const companies = ws?.latest_completed_run?.companies ?? [];
  const [picked, setPicked] = useState("");
  const code = picked || companies[0] || "";
  const fc = useApi<ForecastList>(runId ? `/runs/${runId}/forecasts` : null);
  const f = fc.data?.items.find((x) => x.company_code === code);
  const p = (v: number | null) => (v === null ? "N/A" : `${(v * 100).toFixed(1)}%`);
  const summary = !f || f.status !== "committed" ? null : lang === "hi"
    ? `हमारे सांख्यिकीय मॉडल के अनुसार, ${f.company_code} के अगले ${f.horizon} कारोबारी सत्रों में ${f.benchmark} से बेहतर प्रदर्शन करने की संभावना ${p(f.probability)} है (90% दायरा ${p(f.ci_low)} से ${p(f.ci_high)})। इसका अर्थ है कि लगभग ${p(f.probability_complement)} संभावना है कि ऐसा नहीं होगा। यह अनुमान है, गारंटी नहीं।`
    : `Our statistical model estimates a ${p(f.probability)} chance that ${f.company_code} beats ${f.benchmark} over the next ${f.horizon} trading sessions (90% band ${p(f.ci_low)} to ${p(f.ci_high)}). That also means roughly a ${p(f.probability_complement)} chance it does not. It is an estimate, not a promise.`;

  return (
    <div className="mx-auto max-w-[960px] space-y-5">
      <PageHeader
        title={lang === "hi" ? "शुरुआती मोड" : "Beginner mode"}
        description={lang === "hi" ? "सरल भाषा में समझें कि संभावनाएँ, अनिश्चितता और जोखिम क्या हैं। हिंदी पाठ उन्हीं सत्यापित तथ्यों से बनता है; संख्याएँ और स्रोत वही रहते हैं।" : "Plain-language explanations of probabilities, uncertainty and risk. The Hindi view is generated from the same verified claims — numbers and citations are unchanged."}
        actions={
          <div className="flex gap-1" role="group" aria-label="Language">
            <Button size="sm" variant={lang === "en" ? "primary" : "secondary"} onClick={() => setLang("en")} aria-pressed={lang === "en"}>English</Button>
            <Button size="sm" variant={lang === "hi" ? "primary" : "secondary"} onClick={() => setLang("hi")} aria-pressed={lang === "hi"} lang="hi">हिंदी</Button>
          </div>
        }
      />
      <Notice tone="risk">{lang === "hi" ? "यह केवल शिक्षा के लिए पेपर सिमुलेशन है। कोई वास्तविक ट्रेड या पैसा नहीं। निवेश सलाह नहीं।" : "Educational paper simulation only. No real trades or money. Not investment advice."}</Notice>

      <Section title={lang === "hi" ? "एक कंपनी को सरल भाषा में समझें" : "Explain one company simply"}
        aside={
          <span className="flex items-center gap-2">
            <label htmlFor="lc" className="sr-only">Company</label>
            <select id="lc" value={code} onChange={(e) => setPicked(e.target.value)} className="rounded-md border border-line-strong bg-surface px-2 py-0.5 text-[12.5px]">
              {companies.map((c) => <option key={c}>{c}</option>)}
            </select>
          </span>
        }>
        {!runId ? <EmptyState title="No completed run yet" /> : fc.loading ? <LoadingBlock rows={4} /> : !f ? <EmptyState title="No forecast for this company" /> : f.status !== "committed" ? (
          <p className="p-4 text-[13px] text-ink-2">{lang === "hi" ? "इस कंपनी को पूर्वानुमान से बाहर रखा गया:" : "This company was excluded from forecasting:"} {f.exclusion_reason}</p>
        ) : (
          <div className="space-y-3 p-4" lang={lang}>
            <p className="text-[14px] leading-relaxed text-ink">{summary}</p>
            {canSpeak && summary && <Button size="sm" variant="ghost" onClick={() => speak(summary, lang)}>{lang === "hi" ? "सुनें" : "Listen"}</Button>}
            <div>
              <div className="mb-1 text-[12.5px] font-medium text-ink">{lang === "hi" ? "यह अनुमान इन सत्यापित तथ्यों पर आधारित है:" : "Verified facts the model used:"}</div>
              <ul className="space-y-1">{f.evidence_ids.slice(0, 10).map((id) => <ClaimLine key={id} id={id} lang={lang} />)}</ul>
            </div>
          </div>
        )}
      </Section>

      <Section title={lang === "hi" ? "मुख्य शब्द" : "Key ideas"}>
        <dl className="divide-y divide-line" lang={lang}>
          {TERMS.map((t) => {
            const [term, def] = t[lang];
            return (
              <div key={t.en[0]} className="grid gap-1 px-4 py-3 sm:grid-cols-[180px_1fr]">
                <dt className="text-[13.5px] font-medium text-ink">{term}</dt>
                <dd className="text-[13.5px] leading-relaxed text-ink-2">{def}</dd>
              </div>
            );
          })}
        </dl>
      </Section>
    </div>
  );
}
