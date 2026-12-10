"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import clsx from "clsx";
import { ArrowRight, BookOpen, Briefcase, CircleCheck, Database, FileSearch, Gavel, GraduationCap, Target, Volume2, Zap, type LucideIcon } from "lucide-react";
import { CiteChips } from "@/components/Citations";
import { Badge, Button, EmptyState, LoadingBlock, Notice, PageHeader, ProgressBar, Section, inputClass } from "@/components/ui";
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

type Step = { icon: LucideIcon; href: string; done: boolean; en: [string, string]; hi: [string, string] };

/** Guided path through the product. "Done" is derived from live workspace state only — never from clicks. */
function LearningPath({ lang }: { lang: Lang }) {
  const { ws } = useWorkspace();
  const shocks = useApi<{ items: unknown[] }>(ws?.dataset ? "/shocks?limit=1" : null);
  const hasData = !!ws?.dataset;
  const hasRun = !!ws?.latest_completed_run;
  const steps: Step[] = [
    { icon: Database, href: "/data", done: hasData, en: ["Where the data comes from", "A frozen, anonymised dataset is imported, hashed and cut off at a fixed date. Nothing from the internet is used."], hi: ["डेटा कहाँ से आता है", "एक स्थिर, अनाम डेटासेट आयात किया जाता है, उसका हैश बनता है और एक तय तिथि पर काटा जाता है। इंटरनेट से कुछ नहीं लिया जाता।"] },
    { icon: FileSearch, href: "/evidence", done: hasData && (ws?.dataset?.counts.claims ?? 0) > 0, en: ["How evidence is checked", "Every fact is tied to an exact sentence in a dated source. The firewall holds back rumours, hype and hidden instructions."], hi: ["सबूत कैसे जाँचे जाते हैं", "हर तथ्य किसी दिनांकित स्रोत के सटीक वाक्य से जुड़ा होता है। फ़ायरवॉल अफ़वाहें, प्रचार और छिपे निर्देश रोक देता है।"] },
    { icon: Target, href: "#explain", done: hasRun, en: ["Reading a probability", "A number like 52% is a frequency, not a promise. The band shows how sure the model is."], hi: ["संभावना को पढ़ना", "52% जैसी संख्या एक आवृत्ति है, वादा नहीं। दायरा बताता है कि मॉडल कितना निश्चित है।"] },
    { icon: Gavel, href: "/council", done: hasRun && !!ws?.latest_completed_run?.agents_mode, en: ["Why the council debates", "Bull, Bear, Quant and Forensic argue from the same evidence; a judge weighs them. They explain — they never set the number."], hi: ["परिषद बहस क्यों करती है", "बुल, बेयर, क्वांट और फ़ॉरेंसिक एक ही सबूत से तर्क देते हैं; एक जज उन्हें तौलता है। वे समझाते हैं — संख्या तय नहीं करते।"] },
    { icon: Zap, href: "/shock-lab", done: !!shocks.data?.items.length, en: ["Testing with a shock", "Insert a news item and watch what changes. Fake or unverified items leave the baseline untouched."], hi: ["झटके से परीक्षण", "कोई खबर डालें और देखें क्या बदलता है। नकली या असत्यापित खबरें मूल अनुमान को नहीं बदलतीं।"] },
    { icon: Briefcase, href: "/portfolio", done: hasRun, en: ["Managing risk on paper", "Position and sector caps, a cash buffer and stress tests. Paper money only."], hi: ["कागज़ पर जोखिम प्रबंधन", "हर स्थिति और क्षेत्र की सीमा, नकद बफ़र और तनाव परीक्षण। केवल काग़ज़ी पैसा।"] },
  ];
  const done = steps.filter((s) => s.done).length;
  return (
    <Section
      title={lang === "hi" ? "सीखने का रास्ता" : "Learning path"}
      icon={GraduationCap}
      aside={
        <span className="num">
          {done}/{steps.length} {lang === "hi" ? "उपलब्ध" : "ready"}
        </span>
      }
    >
      <div className="px-5 pt-4">
        <ProgressBar value={done / steps.length} label={lang === "hi" ? "सीखने की प्रगति" : "Learning path progress"} />
        <p className="mt-2 text-[12px] text-muted">
          {lang === "hi" ? "हर चरण तब पूरा माना जाता है जब उसके लिए वास्तविक डेटा मौजूद हो।" : "A step is ticked when the real data it explains exists in this workspace."}
        </p>
      </div>
      <ol className="grid gap-3 p-5 md:grid-cols-2 2xl:grid-cols-3" lang={lang}>
        {steps.map((st, i) => {
          const [title, body] = st[lang];
          return (
            <li key={st.href}>
              <Link
                href={st.href}
                className={clsx("group flex h-full gap-3 rounded-lg border p-4 transition-colors hover:border-teal", st.done ? "border-good/30 bg-good-soft" : "border-line bg-surface-2")}
              >
                <span className={clsx("grid size-9 shrink-0 place-items-center rounded-md", st.done ? "bg-good-soft text-good" : "bg-teal-soft text-teal")}>
                  {st.done ? <CircleCheck className="size-[18px]" aria-hidden="true" /> : <st.icon className="size-[18px]" aria-hidden="true" />}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center justify-between gap-2">
                    <span className="text-[13.5px] font-semibold text-ink">
                      <span className="num mr-1.5 text-muted">{i + 1}.</span>
                      {title}
                    </span>
                    <ArrowRight className="size-4 shrink-0 text-faint transition-transform group-hover:translate-x-0.5 group-hover:text-teal" aria-hidden="true" />
                  </span>
                  <span className="mt-1 block text-[12.5px] leading-relaxed text-ink-2">{body}</span>
                  <span className="sr-only">{st.done ? "(available)" : "(not yet available)"}</span>
                </span>
              </Link>
            </li>
          );
        })}
      </ol>
    </Section>
  );
}

/** 100 cells, one per "similar situation": filled cells = how many would be expected to beat the benchmark. */
function FrequencyGrid({ p, lang }: { p: number; lang: Lang }) {
  const n = Math.round(p * 100);
  return (
    <figure className="flex flex-wrap items-center gap-4">
      <div className="grid grid-cols-10 gap-[3px]" role="img" aria-label={lang === "hi" ? `100 में से लगभग ${n}` : `About ${n} out of 100`}>
        {Array.from({ length: 100 }, (_, i) => (
          <span key={i} className={clsx("size-2.5 rounded-[2px]", i < n ? "bg-chart-a" : "bg-subtle")} />
        ))}
      </div>
      <figcaption className="max-w-xs text-[12.5px] leading-relaxed text-ink-2" lang={lang}>
        {lang === "hi" ? (
          <>
            ऐसी 100 मिलती-जुलती स्थितियों में से लगभग <strong className="num text-ink">{n}</strong> में कंपनी बेंचमार्क से बेहतर करेगी, और लगभग <strong className="num text-ink">{100 - n}</strong> में नहीं।
          </>
        ) : (
          <>
            Out of 100 similar situations, about <strong className="num text-ink">{n}</strong> would beat the benchmark and about <strong className="num text-ink">{100 - n}</strong> would not.
          </>
        )}
      </figcaption>
    </figure>
  );
}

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
    <div className="space-y-6">
      <PageHeader
        eyebrow={lang === "hi" ? "मार्गदर्शन" : "Guide"}
        title={lang === "hi" ? "शुरुआती मोड" : "Beginner Mode"}
        description={lang === "hi" ? "सरल भाषा में समझें कि संभावनाएँ, अनिश्चितता और जोखिम क्या हैं। हिंदी पाठ उन्हीं सत्यापित तथ्यों से बनता है; संख्याएँ और स्रोत वही रहते हैं।" : "Plain-language explanations of probabilities, uncertainty and risk. The Hindi view is generated from the same verified claims — numbers and citations are unchanged."}
        actions={
          <div className="flex gap-1" role="group" aria-label="Language">
            <Button size="sm" variant={lang === "en" ? "primary" : "secondary"} onClick={() => setLang("en")} aria-pressed={lang === "en"}>English</Button>
            <Button size="sm" variant={lang === "hi" ? "primary" : "secondary"} onClick={() => setLang("hi")} aria-pressed={lang === "hi"} lang="hi">हिंदी</Button>
          </div>
        }
      />
      <Notice tone="risk">{lang === "hi" ? "यह केवल शिक्षा के लिए पेपर सिमुलेशन है। कोई वास्तविक ट्रेड या पैसा नहीं। निवेश सलाह नहीं।" : "Educational paper simulation only. No real trades or money. Not investment advice."}</Notice>
      <LearningPath lang={lang} />
      <div className="grid gap-6 2xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">

      <Section id="explain" className="scroll-mt-20" icon={Target} title={lang === "hi" ? "एक कंपनी को सरल भाषा में समझें" : "Explain one company simply"}
        aside={
          <span className="flex items-center gap-2">
            <label htmlFor="lc" className="sr-only">Company</label>
            <select id="lc" value={code} onChange={(e) => setPicked(e.target.value)} className={clsx(inputClass, "h-8 text-[12.5px]")}>
              {companies.map((c) => <option key={c}>{c}</option>)}
            </select>
          </span>
        }>
        {!runId ? <EmptyState title="No completed run yet" /> : fc.loading ? <LoadingBlock rows={4} /> : !f ? <EmptyState title="No forecast for this company" /> : f.status !== "committed" ? (
          <p className="p-4 text-[13px] text-ink-2">{lang === "hi" ? "इस कंपनी को पूर्वानुमान से बाहर रखा गया:" : "This company was excluded from forecasting:"} {f.exclusion_reason}</p>
        ) : (
          <div className="space-y-4 p-5" lang={lang}>
            <div className="flex flex-wrap items-baseline gap-3">
              <span className="num text-[34px] font-semibold leading-none text-ink">{p(f.probability)}</span>
              <Badge tone="muted">
                90% {lang === "hi" ? "दायरा" : "band"} <span className="num">{p(f.ci_low)}–{p(f.ci_high)}</span>
              </Badge>
            </div>
            {f.probability !== null && <FrequencyGrid p={f.probability} lang={lang} />}
            <p className="text-[14px] leading-relaxed text-ink">{summary}</p>
            {canSpeak && summary && (
              <Button size="sm" variant="secondary" icon={Volume2} onClick={() => speak(summary, lang)}>
                {lang === "hi" ? "सुनें" : "Listen"}
              </Button>
            )}
            <div>
              <div className="mb-1 text-[12.5px] font-medium text-ink">{lang === "hi" ? "यह अनुमान इन सत्यापित तथ्यों पर आधारित है:" : "Verified facts the model used:"}</div>
              <ul className="space-y-1">{f.evidence_ids.slice(0, 10).map((id) => <ClaimLine key={id} id={id} lang={lang} />)}</ul>
            </div>
          </div>
        )}
      </Section>

      <Section title={lang === "hi" ? "मुख्य शब्द" : "Key ideas"} icon={BookOpen}>
        <dl className="divide-y divide-line" lang={lang}>
          {TERMS.map((t) => {
            const [term, def] = t[lang];
            return (
              <div key={t.en[0]} className="grid gap-1 px-5 py-3 sm:grid-cols-[170px_1fr]">
                <dt className="text-[13.5px] font-medium text-ink">{term}</dt>
                <dd className="text-[13.5px] leading-relaxed text-ink-2">{def}</dd>
              </div>
            );
          })}
        </dl>
      </Section>
      </div>
    </div>
  );
}
