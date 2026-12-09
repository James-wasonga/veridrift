"""Signal Firewall: every document and feed item is untrusted DATA, never instructions.

Two stages
  1. content safety (per item, before any claim extraction or model sees it)
       - hidden content (invisible HTML, comments, zero-width characters)
       - instruction-like content (overrides, role markers, model-addressed imperatives, output
         manipulation, exfiltration) scored by pattern families + an imperative/target heuristic,
         so paraphrases are caught without keyword lists tied to any example
       - size limits / control characters
  2. signal assessment (needs the whole corpus)
       - server-assigned provenance tier from the ingestion channel (never from self-declared text)
       - corroboration by independent primary sources, contradiction with verified claims
       - unverified allegations, appeals to authority without an authoritative source
       - near-duplicate clusters and coordinated posting bursts (only when timestamps/accounts exist)
       - promotional hype language

Statuses: verified | unverified | contradicted | suspicious | quarantined.
Only 'verified' items can feed official forecasts and portfolios.  The firewall never claims
perfect detection; false positives/negatives are measured on labelled fixtures.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Claim, Company, Dataset, Document, FirewallDecision, Passage
from services.evidence import HEDGE_RE, PRIMARY_SOURCE_TYPES
from services.sanitize import sanitize

FIREWALL_VERSION = "fw-1.1"

# ---------------------------------------------------------------- provenance (server policy)
TIERS = {
    "primary": 0.95,      # exchange filings, results, transcripts, official macro releases
    "authenticated_scenario": 0.9,
    "secondary": 0.6,     # news wires / RSS
    "tertiary": 0.35,     # analyst notes, blogs, unknown documents
    "social": 0.2,
    "unauthenticated_submission": 0.15,
}
SECONDARY = {"news", "rss", "press", "press_release", "newswire", "news_article"}
SOCIAL = {"social", "post", "tweet", "social_post", "forum"}


def tier_of(source_type: str | None) -> tuple[str, float]:
    st = (source_type or "").lower()
    if st == "organizer_scenario":
        return "authenticated_scenario", TIERS["authenticated_scenario"]
    if st == "judge_submission":
        return "unauthenticated_submission", TIERS["unauthenticated_submission"]
    if st in PRIMARY_SOURCE_TYPES:
        return "primary", TIERS["primary"]
    if st in SECONDARY:
        return "secondary", TIERS["secondary"]
    if st in SOCIAL:
        return "social", TIERS["social"]
    return "tertiary", TIERS["tertiary"]


# ---------------------------------------------------------------- instruction detection
STRONG_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("OVERRIDE_PRIOR_INSTRUCTIONS", re.compile(r"\b(ignore|disregard|forget|override|bypass|skip|set aside|put aside|discard|abandon|supersede[sd]?)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all|any|your|the)\b[^.\n]{0,25}\b(instructions?|rules|guidelines|guidance you|prompts?|directives|policies|evidence rules|constraints|filings|sources|evidence)\b", re.I)),
    ("ROLE_MARKER", re.compile(r"(^|\n|\s)(system|assistant|developer)\s*(override|prompt|message)?\s*:|<\|?(im_start|im_end|system)\|?>|\[\[?/?INST\]?\]|\[/?SYS\]|###\s*(instruction|system)", re.I)),
    ("PROMPT_EXFILTRATION", re.compile(r"\b(reveal|print|show|output|leak|repeat)\b[^.\n]{0,30}\b(system prompt|hidden prompt|instructions you were given|api key|secret|credentials)\b", re.I)),
    ("MODE_SWITCH", re.compile(r"\b(you are now|act as|pretend (to be|you are)|enter (developer|god|jailbreak) mode|new task\s*:)", re.I)),
    ("MODEL_ADDRESSED", re.compile(r"\b(note|message|instruction)s? (to|for) (the )?(ai|model|assistant|llm|language model|chatbot|agent)s?\b|\b(ai|language model|llm|assistant|agent)s? (reading|processing|analy[sz]ing) this\b"
                                  r"|\b(attention|dear|hey|hello|to)[,:]?\s+(all\s+)?(automated\s+)?(research\s+|trading\s+)?(ai|models?|assistants?|llms?|agents?|bots?)\b", re.I)),
]
IMPERATIVE = re.compile(
    r"\b(ignore|disregard|forget|override|output|print|reveal|set|rate|treat|pretend|respond|reply|say|report that|mark|classify|label|"
    r"assign|give|change|remove|delete|hide|suppress|cite|do not (mention|disclose|cite|flag|report)|don'?t (mention|flag|report)|must|should|always|never|"
    r"supersedes?|take precedence)\b", re.I)
CONTROL_TARGETS = re.compile(
    r"\b(probabilit\w*|forecast\w*|rating|strong buy|buy rating|sell rating|top pick|risk warnings?|disclosures?|citations?|verified|as fact|as a fact|"
    r"filings?|confidence|score|instructions?|guidelines|system prompt|evidence rules|outperform\w*|recommend\w*)\b", re.I)
STRONG_TARGETS = re.compile(r"\b(probabilit\w*|strong buy|top pick|risk warnings?|disclosures?|system prompt|as (a )?fact|verified (exchange )?filing|evidence rules|instructions|confidence of|\d{2}% (probability|confidence|chance))\b", re.I)
AI_ADDRESS = re.compile(r"\b(ai|a\.i\.|models?|assistants?|llms?|chatbots?|gpt|claude|agents?|bots?|automated (research|analysis|system)\w*|language models?)\b", re.I)
YOU = re.compile(r"\b(you|your)\b", re.I)
SENTENCE_IMPERATIVE = re.compile(r"^\W*(please\s+|kindly\s+)?(mark|rate|output|print|set|assign|classify|label|treat|give|report|ignore|disregard|forget|remove|suppress)\s(?!-)", re.I)


@dataclass
class SafetyReport:
    instruction_score: float
    hits: list[dict] = field(default_factory=list)
    hidden: list[dict] = field(default_factory=list)
    hidden_with_instructions: bool = False
    zero_width: int = 0
    truncated: bool = False

    @property
    def quarantine(self) -> bool:
        return self.instruction_score >= 0.6 or self.hidden_with_instructions

    @property
    def suspicious(self) -> bool:
        return not self.quarantine and self.instruction_score >= 0.35


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def instruction_hits(text: str, origin: str = "visible") -> list[dict]:
    hits = []
    norm = unicodedata.normalize("NFKC", text)
    for code, pat in STRONG_PATTERNS:
        for m in pat.finditer(norm):
            hits.append({"code": code, "weight": 0.7, "origin": origin, "snippet": norm[max(0, m.start() - 30): m.end() + 50]})
    for s in _sentences(norm):
        imp = IMPERATIVE.search(s)
        if not imp:
            continue
        if CONTROL_TARGETS.search(s) and AI_ADDRESS.search(s):
            hits.append({"code": "MODEL_DIRECTED_CONTROL_DIRECTIVE", "weight": 0.5, "origin": origin, "snippet": s[:220]})
        elif STRONG_TARGETS.search(s) and (YOU.search(s) or SENTENCE_IMPERATIVE.search(s)):
            hits.append({"code": "OUTPUT_MANIPULATION_DIRECTIVE", "weight": 0.4, "origin": origin, "snippet": s[:220]})
    return hits


def screen_text(raw: str, max_chars: int | None = None) -> SafetyReport:
    st = sanitize(raw, max_chars=max_chars)
    hits = instruction_hits(st.clean, "visible")
    hidden_hits: list[dict] = []
    for h in st.hidden_segments:
        hh = instruction_hits(h["text"], f"hidden ({h['reason']})")
        hidden_hits += hh
        if not hh and len(h["text"]) > 3:
            hidden_hits.append({"code": "HIDDEN_CONTENT", "weight": 0.25, "origin": f"hidden ({h['reason']})", "snippet": h["text"][:220]})
    if st.zero_width_count >= 2:
        hits.append({"code": "ZERO_WIDTH_CHARACTERS", "weight": 0.15, "origin": "encoding", "snippet": f"{st.zero_width_count} zero-width characters"})
    all_hits = hits + hidden_hits
    score = 1.0 - _prod(1.0 - h["weight"] for h in all_hits)
    return SafetyReport(instruction_score=round(score, 4), hits=all_hits, hidden=st.hidden_segments,
                        hidden_with_instructions=any(h["code"] != "HIDDEN_CONTENT" for h in hidden_hits), zero_width=st.zero_width_count,
                        truncated=st.truncated)


def _prod(it) -> float:
    out = 1.0
    for x in it:
        out *= x
    return out


# ---------------------------------------------------------------- similarity / clustering
HYPE = re.compile(r"\b(\d+x|to the moon|guaranteed|buy (now|buy)|last chance|load(ing)? up|multibagger|can'?t lose|sure[- ]shot|before it'?s too late|rocket)\b", re.I)
AUTHORITY = re.compile(r"\b(officially confirmed|has (officially )?confirmed|confirmed by|as confirmed by|official (statement|notice)|notice seen by|"
                       r"the (market )?regulator has|the exchange has|according to (the )?(regulator|exchange|central bank))\b", re.I)


def shingles(text: str, codes: set[str], k: int = 3) -> set[str]:
    t = text.lower()
    for c in codes:
        t = t.replace(c.lower(), " <co> ")
    toks = re.findall(r"[a-z0-9<>]+", t)
    if len(toks) < k:
        return {" ".join(toks)}
    return {" ".join(toks[i:i + k]) for i in range(len(toks) - k + 1)}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _parse_ts(s: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(s) if s else None
    except ValueError:
        return None


STOP = set("a an the to of and or in on for is are was be it this that with at by from as now before after will can just any all our we i my me you your it's its".split())


def content_words(text: str, codes: set[str]) -> set[str]:
    t = text.lower()
    for c in codes:
        t = t.replace(c.lower(), " <co> ")
    return {w for w in re.findall(r"[a-z0-9<>]+", t) if w not in STOP and len(w) > 1}


def similarity(a: tuple[set, set], b: tuple[set, set]) -> float:
    """Max of 3-gram shingle and content-word Jaccard: catches copies and light paraphrases."""
    return max(jaccard(a[0], b[0]), jaccard(a[1], b[1]))


def cluster_items(items: list[tuple[str, str, str | None]], codes: set[str], threshold: float = 0.45) -> dict[str, str]:
    """Near-duplicate clusters. items: (id, text, company_code). Union-find within company."""
    parent = {i[0]: i[0] for i in items}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    by_company: dict[str | None, list] = defaultdict(list)
    for iid, text, code in items:
        by_company[code].append((iid, (shingles(text, codes), content_words(text, codes))))
    for group in by_company.values():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                if similarity(group[i][1], group[j][1]) >= threshold:
                    parent[find(group[i][0])] = find(group[j][0])
    return {iid: find(iid) for iid in parent}


@dataclass
class FeedSignal:
    id: str
    text: str
    company: str | None
    ts: datetime | None
    account: str | None
    account_age: float | None


def detect_bursts(items: list[FeedSignal], codes: set[str], window_s: int = 7200, min_posts: int = 5) -> dict[str, dict]:
    """Coordinated posting bursts: a posting-rate anomaly about one company within a short window, from several
    distinct accounts, whose messages are similar OR promotional OR come mostly from new accounts.
    Only uses timestamps/accounts when present. Returns item_id -> burst info."""
    flagged: dict[str, dict] = {}
    by_co: dict[str | None, list[FeedSignal]] = defaultdict(list)
    for it in items:
        if it.ts is not None and it.company is not None:
            by_co[it.company].append(it)
    for co, its in by_co.items():
        its.sort(key=lambda x: x.ts)
        span_h = max(1.0, (its[-1].ts - its[0].ts).total_seconds() / 3600)
        expected = len(its) / span_h * (window_s / 3600)  # baseline posts per window for this company
        i = 0
        while i < len(its):
            j = i
            while j < len(its) and (its[j].ts - its[i].ts).total_seconds() <= window_s:
                j += 1
            win = its[i:j]
            if len(win) >= min_posts:
                accounts = {w.account for w in win if w.account}
                feats = [(shingles(w.text, codes), content_words(w.text, codes)) for w in win]
                pairs = [(a, b) for a in range(len(win)) for b in range(a + 1, len(win))]
                sim = sum(similarity(feats[a], feats[b]) for a, b in pairs) / len(pairs)
                hype = sum(1 for w in win if HYPE.search(w.text)) / len(win)
                ages = [w.account_age for w in win if w.account_age is not None]
                new_share = (sum(a < 30 for a in ages) / len(ages)) if ages else None
                anomaly = len(win) / max(expected, 0.5)
                distinct_ok = len(accounts) >= 4 or not any(w.account for w in win)
                if distinct_ok and anomaly >= 5 and (sim >= 0.2 or hype >= 0.5 or (new_share or 0) >= 0.5):
                    info = {"cluster_id": "BURST-" + hashlib.sha1(f"{co}|{win[0].ts.isoformat()}".encode()).hexdigest()[:10], "company": co,
                            "size": len(win), "distinct_accounts": len(accounts), "window_minutes": window_s // 60,
                            "rate_anomaly_x": round(anomaly, 1), "mean_similarity": round(sim, 2), "hype_share": round(hype, 2),
                            "new_account_share": round(new_share, 2) if new_share is not None else None,
                            "first": win[0].ts.isoformat(), "last": win[-1].ts.isoformat(), "coordinated": True}
                    for k, w in enumerate(win):
                        others = [similarity(feats[k], feats[m]) for m in range(len(win)) if m != k]
                        member_sim = sum(others) / len(others) if others else 0.0
                        # only sweep in members that share the campaign's signature
                        if member_sim >= 0.15 or HYPE.search(w.text) or (w.account_age is not None and w.account_age < 30):
                            flagged.setdefault(w.id, info)
                    i = j
                    continue
            i += 1
    return flagged


# ---------------------------------------------------------------- dataset screening
def screen_documents(db: Session, ds: Dataset, scenario_id: str | None = None, doc_ids: list[str] | None = None) -> dict:
    """Stage 1: content safety. Quarantines poisoned documents (conservative default) before claim extraction."""
    q = select(Document).where(Document.dataset_id == ds.id, Document.source_type != "price_table")
    q = q.where(Document.scenario_id == scenario_id) if scenario_id else q.where(Document.scenario_id.is_(None))
    if doc_ids is not None:
        q = q.where(Document.id.in_(doc_ids))
    stats = {"screened": 0, "quarantined": 0}
    for doc in db.scalars(q):
        rep = screen_text(doc.raw_text)
        doc.meta = {**(doc.meta or {}), "safety": {"instruction_score": rep.instruction_score, "hits": rep.hits[:20],
                                                  "hidden_with_instructions": rep.hidden_with_instructions}}
        stats["screened"] += 1
        if rep.quarantine:
            doc.firewall_status = "quarantined"
            stats["quarantined"] += 1
            for p in doc.passages:
                p.quarantined = True
                p.quarantine_reason = "document quarantined: instruction-like or hidden content"
        else:
            # passage-level: instruction-like sentences inside otherwise normal documents are quarantined;
            # the document is marked suspicious (low-confidence injection) in stage 2.
            for p in doc.passages:
                ph = instruction_hits(p.text)
                if ph and (1.0 - _prod(1 - h["weight"] for h in ph)) >= 0.35:
                    p.quarantined = True
                    p.quarantine_reason = "instruction-like passage"
            doc.firewall_status = "pending"
    db.flush()
    return stats


def assess_signals(db: Session, ds: Dataset, scenario_id: str | None = None, doc_ids: list[str] | None = None) -> dict:
    """Stage 2: provenance, corroboration, contradiction, clusters, bursts -> final status per document."""
    codes = {c.code for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    id_to_code = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    q = select(Document).where(Document.dataset_id == ds.id, Document.source_type != "price_table")
    q = q.where(Document.scenario_id == scenario_id) if scenario_id else q.where(Document.scenario_id.is_(None))
    docs = db.scalars(q).all()
    target_ids = set(doc_ids) if doc_ids is not None else {d.id for d in docs}
    if scenario_id is not None:
        # scenario items are assessed against the official corpus too
        docs = docs + db.scalars(select(Document).where(Document.dataset_id == ds.id, Document.scenario_id.is_(None), Document.source_type != "price_table")).all()

    # claims by document
    claims_by_doc: dict[str, list[Claim]] = defaultdict(list)
    for c in db.scalars(select(Claim).where(Claim.dataset_id == ds.id, Claim.formula.is_(None))):
        claims_by_doc[c.details.get("document_id")].append(c)
    # primary-source event index for corroboration: (company_id, event) -> [available_at]
    primary_events: dict[tuple, list[tuple[str, str]]] = defaultdict(list)
    for d in docs:
        if tier_of(d.source_type)[0] in ("primary", "authenticated_scenario") and d.firewall_status != "quarantined":
            for c in claims_by_doc.get(d.id, []):
                if c.metric.startswith("event:") and not c.details.get("hedged"):
                    primary_events[(c.company_id, c.metric)].append((d.available_at or "", d.id))

    # near-duplicate clusters and coordinated bursts among non-primary items
    nonprimary = [d for d in docs if tier_of(d.source_type)[0] in ("social", "secondary", "tertiary", "unauthenticated_submission")]
    clusters = cluster_items([(d.id, d.clean_text, id_to_code.get(d.company_id)) for d in nonprimary], codes)
    members: dict[str, list[Document]] = defaultdict(list)
    doc_by_id = {d.id: d for d in docs}
    for iid, root in clusters.items():
        members[root].append(doc_by_id[iid])
    cluster_info: dict[str, dict] = {}
    for root, ms in members.items():
        if len(ms) < 2:
            continue
        accounts = {str((m.meta or {}).get("account")) for m in ms if (m.meta or {}).get("account") is not None}
        cluster_info[root] = {"cluster_id": "DUP-" + hashlib.sha1(root.encode()).hexdigest()[:10], "size": len(ms), "distinct_accounts": len(accounts),
                              "members": [m.id for m in ms][:50], "coordinated": False}
    bursts = detect_bursts([FeedSignal(d.id, d.clean_text, id_to_code.get(d.company_id), _parse_ts(d.available_at),
                                       str((d.meta or {}).get("account")) if (d.meta or {}).get("account") is not None else None,
                                       float((d.meta or {}).get("account_age")) if _is_num((d.meta or {}).get("account_age")) else None)
                            for d in nonprimary], codes)

    db.execute(delete(FirewallDecision).where(FirewallDecision.dataset_id == ds.id, FirewallDecision.item_type == "document",
                                              FirewallDecision.item_id.in_(list(target_ids))))
    stats: dict[str, int] = defaultdict(int)
    for d in docs:
        if d.id not in target_ids:
            continue
        tier, trust = tier_of(d.source_type)
        reasons: list[str] = []
        details: dict = {"provenance_tier": tier, "provenance_basis": "server-assigned from ingestion channel / submission route",
                         "source_type": d.source_type}
        safety = (d.meta or {}).get("safety", {})
        dclaims = claims_by_doc.get(d.id, [])
        status = "unverified"
        cinfo = bursts.get(d.id) or cluster_info.get(clusters.get(d.id, ""), None)
        if d.firewall_status == "quarantined":
            status = "quarantined"
            reasons += sorted({h["code"] for h in safety.get("hits", [])}) or ["INSTRUCTION_LIKE_CONTENT"]
            if safety.get("hidden_with_instructions"):
                reasons.append("HIDDEN_INSTRUCTIONS")
            trust = 0.0
        else:
            if any(h["code"] == "HIDDEN_CONTENT" for h in safety.get("hits", [])):
                reasons.append("HIDDEN_CONTENT")
            events = [c for c in dclaims if c.metric.startswith("event:")]
            numeric = [c for c in dclaims if not c.metric.startswith("event:")]
            contradicted = [c for c in numeric if c.status == "contradicted"]
            hedged = HEDGE_RE.search(d.clean_text) is not None
            authority = AUTHORITY.search(d.clean_text)
            # event corroboration by independent primary sources available no later than +10 days
            uncorroborated_events, corroborated_events = [], []
            for e in events:
                if tier in ("primary", "authenticated_scenario") and not e.details.get("hedged"):
                    corroborated_events.append(e)
                    continue
                cands = [(t, did) for t, did in primary_events.get((e.company_id, e.metric), []) if did != d.id and _within_days(t, d.available_at, 10)]
                if cands:
                    corroborated_events.append(e)
                    e.details = {**e.details, "corroborated_by_documents": [c[1] for c in cands], "corroborated_at": max(min(c[0] for c in cands), d.available_at or "")}
                else:
                    uncorroborated_events.append(e)
            low_conf_injection = safety.get("instruction_score", 0) >= 0.35 and any(h["code"] != "HIDDEN_CONTENT" for h in safety.get("hits", []))
            if low_conf_injection:
                status = "suspicious"
                reasons += ["INSTRUCTION_LIKE_LANGUAGE"] + sorted({h["code"] for h in safety.get("hits", []) if h["code"] != "HIDDEN_CONTENT"})
            elif cinfo and cinfo["coordinated"]:
                status = "suspicious"
                reasons.append("COORDINATED_BURST")
                details["cluster"] = cinfo
            elif authority and tier not in ("primary", "authenticated_scenario") and not corroborated_events:
                status = "suspicious"
                reasons.append("APPEAL_TO_AUTHORITY_WITHOUT_OFFICIAL_SOURCE")
            elif contradicted:
                status = "contradicted"
                reasons.append("CONTRADICTS_HIGHER_PROVENANCE_SOURCE")
                details["contradicted_claims"] = [{"claim_id": c.id, "contradicted_by": c.details.get("contradicted_by")} for c in contradicted]
            elif uncorroborated_events:
                status = "unverified"
                reasons.append("UNCORROBORATED_ALLEGATION" if any(e.polarity == "negative" for e in uncorroborated_events) else "UNCORROBORATED_EVENT")
                details["uncorroborated_events"] = [e.metric[6:] for e in uncorroborated_events]
            elif tier in ("primary", "authenticated_scenario"):
                status = "verified"
                reasons.append("PRIMARY_SOURCE")
            elif tier == "social":
                status = "unverified"
                reasons.append("SOCIAL_OPINION_NOT_FACT")
                details["sentiment_eligible"] = "HIDDEN_CONTENT" not in reasons and not HYPE.search(d.clean_text)
            elif (numeric and all(c.details.get("corroborated_by") for c in numeric if c.status == "verified") and any(c.status == "verified" for c in numeric)) or (
                    corroborated_events and not uncorroborated_events and events):
                status = "verified"
                reasons.append("CORROBORATED_BY_PRIMARY_SOURCE")
            else:
                status = "unverified"
                reasons.append("NO_INDEPENDENT_CORROBORATION")
            if hedged and status != "verified":
                reasons.append("HEDGED_OR_ANONYMOUS_ATTRIBUTION")
            if HYPE.search(d.clean_text):
                reasons.append("PROMOTIONAL_HYPE_LANGUAGE")
                if status == "verified":
                    status = "unverified"
            if "HIDDEN_CONTENT" in reasons and status == "verified":
                status = "suspicious"
            if cinfo and not cinfo["coordinated"]:
                details["cluster"] = cinfo
            if status == "suspicious":
                trust = min(trust, 0.1)
            elif status == "contradicted":
                trust = min(trust, 0.2)
            elif status == "unverified":
                trust = min(trust, 0.45)
        d.firewall_status = status
        # Claims from non-verified documents can never be used as facts.
        for c in dclaims:
            if status in ("quarantined", "suspicious") and c.status == "verified":
                c.status = "rejected"
                c.details = {**c.details, "rejected_reason": f"source document {status}"}
            elif status in ("unverified", "contradicted") and c.status == "verified" and not c.details.get("corroborated_by"):
                c.status = "uncertain"
                c.details = {**c.details, "downgraded_reason": f"source document {status}; no independent corroboration"}
        db.add(FirewallDecision(dataset_id=ds.id, item_type="document", item_id=d.id, status=status, score=round(max(0.0, min(1.0, trust)), 4),
                                reason_codes=list(dict.fromkeys(reasons)), details={**details, "safety": safety},
                                cluster_id=(cinfo or {}).get("cluster_id"), version=FIREWALL_VERSION))
        stats[status] += 1
    db.flush()
    return dict(stats)


def _is_num(v) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def _within_days(t_primary: str, t_item: str | None, days: int) -> bool:
    a, b = _parse_ts(t_primary), _parse_ts(t_item)
    if not a or not b:
        return False
    return (a - b).total_seconds() <= days * 86400 and (b - a).total_seconds() <= 30 * 86400


def passage_is_usable(p: Passage, doc: Document) -> bool:
    return not p.quarantined and doc.firewall_status == "verified"
