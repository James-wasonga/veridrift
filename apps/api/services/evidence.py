"""Evidence Genome Engine: atomic claims with exact, verifiable citations.

Claim life-cycle
  extract  -> rule-based extraction of (entity, metric, period, value, unit, polarity) from a sentence;
              the citation is the exact sentence with passage-relative character offsets.
  verify   -> server-side checks (never trusts the extractor or an LLM):
              passage exists & belongs to dataset, quote == passage[start:end], availability <= claim time,
              entity / period / unit alignment, the value is literally present in the quote,
              metric wording present, and a lexical-numeric entailment verdict
              (supported / contradicted / uncertain). Exact quotation alone is NOT treated as proof:
              hedged or attributed speculation ("sources say", "may") is 'uncertain'.
  relate   -> contradictions (same entity/metric/period, different value) and corroboration
              by independent sources; derived claims carry formula + input claim ids.

Only claims with status 'verified' from documents the firewall did not reject may enter a factual thesis.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Claim, ClaimCitation, Company, Contradiction, Dataset, Document, Passage, Price

EVIDENCE_VERSION = "evidence-1.0"

NUM_RE = re.compile(
    r"(?P<sign>[+\-−])?\s?(?P<cur>₹|Rs\.?\s?|INR\s?)?(?P<num>\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*"
    r"(?P<unit>lakh crore|crore|cr\b|lakh|million|mn\b|billion|bn\b|%|per cent|percent|basis points|bps|bp\b|x\b|times)?",
    re.I,
)
PERIOD_RE = re.compile(r"\b(Q[1-4]\s?FY\s?'?\d{2,4}|H[12]\s?FY\s?'?\d{2,4}|FY\s?'?\d{2,4})\b", re.I)
HEDGE_RE = re.compile(
    r"\b(sources? (say|said|claim)|reportedly|allegedly|alleged|rumou?r|unconfirmed|unverified|may|might|could|speculat\w*|"
    r"insiders? (tell|say|said)|whistleblower claims?|it is believed|according to (unnamed|anonymous)|claims?\b|expected to|likely)\b",
    re.I,
)
COMPARATIVE_RE = re.compile(r"\b(compared with|compared to|against|versus|vs\.?|from)\b", re.I)


@dataclass(frozen=True)
class MetricSpec:
    key: str
    pattern: re.Pattern
    units: tuple[str, ...]
    polarity_up: str = "neutral"  # polarity when the value rises


METRICS: list[MetricSpec] = [
    MetricSpec("revenue", re.compile(r"revenue from operations|total revenue|net sales|revenues?\b|total income", re.I), ("INR_crore", "INR_lakh_crore", "INR_mn", "INR_bn")),
    MetricSpec("net_profit", re.compile(r"net profit|profit after tax|\bPAT\b|net income", re.I), ("INR_crore", "INR_lakh_crore", "INR_mn", "INR_bn")),
    MetricSpec("ebitda_margin", re.compile(r"EBITDA margin|operating margin", re.I), ("pct",)),
    MetricSpec("debt_to_equity", re.compile(r"(?:net )?debt[- ]to[- ]equity(?: ratio)?|debt[- ]equity(?: ratio)?", re.I), ("ratio",)),
    MetricSpec("revenue_growth_guidance", re.compile(r"guid\w*(?: to)? revenue growth|revenue growth guidance", re.I), ("pct",)),
    MetricSpec("policy_rate_change", re.compile(r"(?:policy )?repo rate(?: change)?(?:\s*:)?|(?:raised|reduced|cut|hiked|lowered) the (?:policy )?repo rate", re.I), ("bps",)),
    MetricSpec("policy_repo_rate", re.compile(r"(?:policy )?repo rate", re.I), ("pct",)),
    MetricSpec("cpi_inflation", re.compile(r"consumer price inflation|CPI inflation|\binflation\b", re.I), ("pct",)),
    MetricSpec("order_value", re.compile(r"order (?:worth|valued at|of)", re.I), ("INR_crore", "INR_lakh_crore")),
    MetricSpec("buyback_amount", re.compile(r"buyback", re.I), ("INR_crore", "INR_lakh_crore")),
    MetricSpec("dividend_per_share", re.compile(r"dividend of", re.I), ("INR",)),
]

# Company events (qualitative). Polarity is the conventional market reading, not a forecast.
EVENTS: list[tuple[str, re.Pattern, str]] = [
    ("allegation_fraud", re.compile(r"\b(fraud\w*|fudg\w*|fake (books|accounts)|cooked (the )?books|accounting irregularit\w*|money laundering|scam|siphon\w*|hidden debt)\b", re.I), "negative"),
    ("regulatory_action", re.compile(r"\b(under investigation|probe|raid(ed|s)?|arrest(ed)?|show[- ]cause|penalt(y|ies) imposed|regulators? will announce action)\b", re.I), "negative"),
    ("default", re.compile(r"\b(default(ed)? on|missed (a )?(bond|interest|debt) payment)\b", re.I), "negative"),
    ("delisting", re.compile(r"\bdelist(ed|ing)?\b", re.I), "negative"),
    ("auditor_resignation", re.compile(r"\bauditor (has )?resign\w*", re.I), "negative"),
    ("rating_downgrade", re.compile(r"\b(downgrad\w*|outlook to negative|rating outlook (to )?negative)\b", re.I), "negative"),
    ("rating_upgrade", re.compile(r"\b(upgrad\w* (the )?(credit )?rating|outlook to positive)\b", re.I), "positive"),
    ("operational_disruption", re.compile(r"\b(unplanned outage|operations? .{0,40}suspended|plant shutdown|production halt\w*)\b", re.I), "negative"),
    ("order_win", re.compile(r"\b(received an order|order win|bagged an order|contract win)\b", re.I), "positive"),
    ("buyback", re.compile(r"\bbuyback\b", re.I), "positive"),
    ("management_exit", re.compile(r"\b(CEO|CFO|managing director|chief executive) (has )?(resigned|quit|stepped down)\b", re.I), "negative"),
]
PRIMARY_SOURCE_TYPES = {"quarterly_results", "exchange_filing", "earnings_call", "annual_report", "filing", "results", "financial_results",
                        "macro_policy", "macro_data", "regulatory_filing", "corporate_announcement", "organizer_scenario"}


def unit_of(m: re.Match) -> str | None:
    u = (m.group("unit") or "").lower().strip()
    cur = bool(m.group("cur"))
    if u in ("crore", "cr"):
        return "INR_crore"
    if u == "lakh crore":
        return "INR_lakh_crore"
    if u in ("million", "mn"):
        return "INR_mn" if cur else "count_mn"
    if u in ("billion", "bn"):
        return "INR_bn" if cur else "count_bn"
    if u in ("%", "per cent", "percent"):
        return "pct"
    if u in ("basis points", "bps", "bp"):
        return "bps"
    if u in ("x", "times"):
        return "ratio"
    if cur:
        return "INR"
    return "ratio" if "." in m.group("num") else "number"


def parse_number(m: re.Match) -> float:
    v = float(m.group("num").replace(",", ""))
    if m.group("sign") in ("-", "−"):
        v = -v
    return v


def numbers_in(text: str) -> list[tuple[float, str | None, int, int]]:
    out = []
    for m in NUM_RE.finditer(text):
        # ignore numbers that are part of identifiers/periods (e.g. "FY31", "SYN-A01", "Q3")
        s = m.start("num")
        if s > 0 and (text[s - 1].isalpha() or text[s - 1] in "-_"):
            continue
        out.append((parse_number(m), unit_of(m), m.start(), m.end()))
    return out


def value_in_text(value: float, unit: str | None, text: str, rel_tol: float = 0.0005) -> bool:
    for v, u, _a, _b in numbers_in(text):
        if unit and u != unit and not (unit == "ratio" and u in ("number", "ratio")) and not (unit == "bps" and u == "bps"):
            continue
        if abs(v - value) <= max(abs(value) * rel_tol, 1e-9) or abs(abs(v) - abs(value)) <= max(abs(value) * rel_tol, 1e-9):
            return True
    return False


SENT_RE = re.compile(r"[^.!?]+(?:\.(?=\d)[^.!?]*)*[.!?]?", re.S)


def sentences(text: str) -> list[tuple[int, int]]:
    """Sentence spans; decimal points inside numbers do not split sentences."""
    spans, start = [], 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in ".!?":
            nxt = text[i + 1] if i + 1 < len(text) else " "
            prv = text[i - 1] if i > 0 else " "
            if ch == "." and (nxt.isdigit() and prv.isdigit()):
                i += 1
                continue
            if nxt.isspace() or i + 1 == len(text):
                spans.append((start, i + 1))
                start = i + 1
        i += 1
    if start < len(text) and text[start:].strip():
        spans.append((start, len(text)))
    out = []
    for a, b in spans:
        while a < b and text[a].isspace():
            a += 1
        if b > a:
            out.append((a, b))
    return out


def claim_id(*parts: str) -> str:
    return "CLM-" + hashlib.sha1("|".join(parts).encode()).hexdigest()[:14]


@dataclass
class Extracted:
    metric: str
    value: float | None
    unit: str | None
    period: str | None
    polarity: str
    claim_type: str
    quote: str
    q_start: int
    q_end: int
    hedged: bool
    company_code: str | None
    details: dict = field(default_factory=dict)


def _norm_period(p: str | None) -> str | None:
    if not p:
        return None
    p = re.sub(r"\s+", " ", p.upper().replace("'", "")).strip()
    return re.sub(r"(Q[1-4]|H[12]) ?FY ?", lambda m: f"{m.group(1)} FY", p).replace("FY ", "FY")


def extract_from_passage(text: str, doc_period: str | None, company_code: str | None, known_codes: set[str]) -> list[Extracted]:
    out: list[Extracted] = []
    for a, b in sentences(text):
        sent = text[a:b]
        hedged = bool(HEDGE_RE.search(sent))
        pm = PERIOD_RE.search(sent)
        period = _norm_period(pm.group(1)) if pm else doc_period
        mentioned = {c for c in known_codes if re.search(rf"(?<![A-Za-z0-9-]){re.escape(c)}(?![A-Za-z0-9-])", sent)}
        entity = company_code
        if len(mentioned) == 1 and company_code not in mentioned:
            entity = next(iter(mentioned))
        used_numbers: set[int] = set()  # absolute start offsets of numbers already attributed to a metric
        for spec in METRICS:
            for mm in spec.pattern.finditer(sent):
                nums = [n for n in numbers_in(sent[mm.end():]) if n[1] in spec.units and mm.end() + n[2] not in used_numbers]
                if not nums:
                    continue
                v, u, ns, ne = nums[0]
                if spec.key == "policy_rate_change":
                    pre = sent[: mm.end()].lower()
                    if re.search(r"reduc|cut|lower", pre) and v > 0:
                        v = -v
                comparative_tail = sent[mm.end(): mm.end() + ns]
                if COMPARATIVE_RE.search(comparative_tail):
                    continue  # the first number belongs to a comparison clause; skip
                used_numbers.add(mm.end() + ns)
                out.append(Extracted(spec.key, v, u, period, "neutral", "fact", sent, a, b, hedged, entity,
                                     {"metric_text": mm.group(0), "value_text": sent[mm.end() + ns: mm.end() + ne].strip()}))
                # comparative prior-period value in the same sentence
                rest_off = mm.end() + ne
                rest = sent[rest_off:]
                cm = COMPARATIVE_RE.search(rest)
                if cm:
                    later = [n for n in numbers_in(rest[cm.end():]) if n[1] == u]
                    if later:
                        used_numbers.add(rest_off + cm.end() + later[0][2])
                        out.append(Extracted(f"{spec.key}_prior_year_comparative", later[0][0], u, period, "neutral", "fact", sent, a, b, hedged, entity,
                                             {"metric_text": mm.group(0), "comparative": cm.group(0)}))
                break
        for key, pat, pol in EVENTS:
            em = pat.search(sent)
            if em:
                out.append(Extracted(f"event:{key}", None, None, period, pol, "fact", sent, a, b, hedged, entity, {"trigger": em.group(0)}))
    return out


def doc_period_of(doc: Document) -> str | None:
    m = PERIOD_RE.search(doc.title or "") or PERIOD_RE.search((doc.clean_text or "")[:400])
    return _norm_period(m.group(1)) if m else None


METRIC_LABEL = {
    "revenue": "Revenue from operations", "net_profit": "Net profit", "ebitda_margin": "EBITDA margin", "debt_to_equity": "Net debt to equity",
    "revenue_growth_guidance": "Revenue growth guidance", "policy_rate_change": "Policy repo rate change", "policy_repo_rate": "Policy repo rate",
    "cpi_inflation": "CPI inflation", "order_value": "Order value", "buyback_amount": "Buyback amount", "dividend_per_share": "Dividend per share",
    "revenue_growth_yoy": "Revenue growth (year on year, derived)",
}


def fmt_value(v: float | None, unit: str | None) -> str:
    if v is None:
        return ""
    if unit == "INR_crore":
        return f"₹{v:,.1f} crore"
    if unit == "INR_lakh_crore":
        return f"₹{v:,.2f} lakh crore"
    if unit == "pct":
        return f"{v:.2f}".rstrip("0").rstrip(".") + "%"
    if unit == "bps":
        return f"{v:+.0f} bps"
    if unit == "INR":
        return f"₹{v:,.2f}"
    return f"{v:,.2f}"


def build_statement(code: str | None, metric: str, period: str | None, value: float | None, unit: str | None) -> str:
    who = code or "Macro"
    if metric.startswith("event:"):
        return f"{who}: {metric[6:].replace('_', ' ')} reported"
    label = METRIC_LABEL.get(metric.replace("_prior_year_comparative", ""), metric.replace("_", " "))
    if metric.endswith("_prior_year_comparative"):
        label += " (prior-year comparative)"
    return f"{who} {label}{' for ' + period if period else ''}: {fmt_value(value, unit)}"


# ----------------------------------------------------------------------------------------------
# verification


def verify_citation(db: Session, claim: Claim, cit: ClaimCitation, ds: Dataset) -> dict:
    """Independent server-side check of one citation. Returns {ok, checks, entailment}."""
    checks: dict[str, bool | str] = {}
    p = db.get(Passage, cit.passage_id)
    checks["passage_exists"] = p is not None
    if p is None:
        return {"ok": False, "checks": checks, "entailment": "uncertain"}
    doc = db.get(Document, p.document_id)
    checks["same_dataset"] = doc is not None and doc.dataset_id == ds.id
    checks["quote_matches_offsets"] = p.text[cit.char_start:cit.char_end] == cit.quote and len(cit.quote) > 0
    checks["passage_hash_intact"] = hashlib.sha256(p.text.encode()).hexdigest() == p.hash
    checks["not_quarantined"] = not p.quarantined
    if doc is not None and doc.source_type == "price_table":
        session = p.id.rsplit("#", 1)[-1]
        row_time = f"{session}T23:59:59"
        checks["available_by_claim_time"] = claim.available_at is None or row_time <= claim.available_at
        checks["entity_aligned"] = (doc.meta or {}).get("company_code", "") in cit.quote
        # formula claims (e.g. 20-session change) are checked by server recomputation, not by quote
        checks["value_present"] = bool(claim.formula) or (claim.value is not None and value_in_text(claim.value, None, cit.quote))
        entail = "supported" if all(checks.values()) else "contradicted"
        return {"ok": all(checks.values()), "checks": checks, "entailment": entail}
    checks["available_by_claim_time"] = doc.available_at is not None and (claim.available_at is None or doc.available_at <= claim.available_at)
    code = None
    if claim.company_id:
        comp = db.get(Company, claim.company_id)
        code = comp.code if comp else None
        mentioned_other = re.findall(r"(?<![A-Za-z0-9-])(SYN-[A-Z]\d{2}|[A-Z]{1,6}\d{1,3})(?![A-Za-z0-9-])", cit.quote)
        others = [m for m in mentioned_other if m != code and db.scalar(select(Company.id).where(Company.dataset_id == ds.id, Company.code == m))]
        checks["entity_aligned"] = (doc.company_id == claim.company_id or code in cit.quote) and not others
    else:
        checks["entity_aligned"] = True
    if claim.period and claim.metric != "revenue_growth_yoy":
        hay = cit.quote + " " + (doc.title or "")
        checks["period_aligned"] = (claim.period.replace(" ", "") in re.sub(r"\s+", "", hay.upper().replace("'", ""))
                                    or claim.period == (doc.event_date or "")[:10])  # period taken from the document's own dated metadata
    else:
        checks["period_aligned"] = True
    entail = "uncertain"
    if claim.metric.startswith("event:"):
        key = claim.metric[6:]
        pat = next((p_ for k, p_, _ in EVENTS if k == key), None)
        checks["event_wording_present"] = bool(pat and pat.search(cit.quote))
        checks["value_present"] = True
        checks["unit_aligned"] = True
        entail = "supported" if checks["event_wording_present"] else "contradicted"
    else:
        base_metric = claim.metric.replace("_prior_year_comparative", "")
        spec = next((s for s in METRICS if s.key == base_metric), None)
        checks["metric_wording_present"] = bool(spec and spec.pattern.search(cit.quote))
        checks["unit_aligned"] = bool(spec and claim.unit in spec.units)
        checks["value_present"] = claim.value is not None and value_in_text(claim.value, claim.unit, cit.quote)
        if checks["metric_wording_present"] and checks["value_present"] and checks["unit_aligned"]:
            entail = "supported"
        elif checks["metric_wording_present"] and not checks["value_present"]:
            entail = "contradicted"
    if HEDGE_RE.search(cit.quote) and entail == "supported":
        entail = "uncertain"
        checks["hedged_or_attributed_language"] = "present — speculation is not entailment"
    ok = all(v is True for k, v in checks.items() if k != "hedged_or_attributed_language")
    return {"ok": ok, "checks": checks, "entailment": entail}


def verify_claim(db: Session, claim: Claim, ds: Dataset) -> str:
    results = [verify_citation(db, claim, c, ds) for c in claim.citations]
    for c, r in zip(claim.citations, results, strict=True):
        c.verified = r["ok"] and r["entailment"] == "supported"
        c.check_details = r
    if not results:
        claim.status, claim.entailment = "rejected", "uncertain"
    elif all(r["ok"] and r["entailment"] == "supported" for r in results):
        claim.status, claim.entailment = "verified", "supported"
    elif any(r["entailment"] == "contradicted" for r in results):
        claim.status, claim.entailment = "rejected", "contradicted"
    else:
        claim.status, claim.entailment = "uncertain", results[0]["entailment"]
    return claim.status


def verify_derived(db: Session, claim: Claim) -> str:
    """A derived claim is verified only if every input is verified and the formula reproduces the value."""
    inputs = [db.get(Claim, cid) for cid in claim.input_claim_ids]
    if not inputs or any(i is None or i.status != "verified" for i in inputs):
        claim.status = "uncertain"
        return claim.status
    recomputed = evaluate_formula(claim.formula or "", [i.value for i in inputs])
    ok = recomputed is not None and claim.value is not None and abs(recomputed - claim.value) <= 1e-6 * max(1.0, abs(claim.value))
    claim.status = "verified" if ok else "rejected"
    claim.entailment = "supported" if ok else "contradicted"
    claim.details = {**(claim.details or {}), "recomputed": recomputed}
    return claim.status


def evaluate_formula(formula: str, vals: list[float | None]) -> float | None:
    """Whitelisted formulas only (no eval)."""
    if any(v is None for v in vals):
        return None
    if formula == "(a / b - 1) * 100" and len(vals) == 2 and vals[1]:
        return round((vals[0] / vals[1] - 1) * 100, 6)
    if formula == "(close_end / close_start - 1) * 100" and len(vals) == 2 and vals[1]:
        return round((vals[0] / vals[1] - 1) * 100, 6)
    if formula == "a - b" and len(vals) == 2:
        return round(vals[0] - vals[1], 6)
    return None


# ----------------------------------------------------------------------------------------------
# dataset-level processing


def extract_dataset_claims(db: Session, ds: Dataset, scenario_id: str | None = None, doc_ids: list[str] | None = None) -> int:
    codes = {c.code: c.id for c in db.scalars(select(Company).where(Company.dataset_id == ds.id, Company.kind == "equity"))}
    id_to_code = {v: k for k, v in codes.items()}
    q = select(Document).where(Document.dataset_id == ds.id, Document.source_type != "price_table")
    q = q.where(Document.scenario_id == scenario_id) if scenario_id else q.where(Document.scenario_id.is_(None))
    if doc_ids is not None:
        q = q.where(Document.id.in_(doc_ids))
    n = 0
    for doc in db.scalars(q):
        if doc.firewall_status == "quarantined":
            continue
        period = doc_period_of(doc)
        for p in doc.passages:
            if p.quarantined:
                continue
            for ex in extract_from_passage(p.text, period, id_to_code.get(doc.company_id) if doc.company_id else None, set(codes)):
                is_macro = ex.metric in ("policy_rate_change", "policy_repo_rate", "cpi_inflation") and ex.company_code is None
                if ex.company_code is None and not is_macro:
                    continue
                cid = claim_id(p.id, str(ex.q_start), ex.metric, str(ex.value))
                if db.get(Claim, cid):
                    continue
                c = Claim(id=cid, dataset_id=ds.id, company_id=codes.get(ex.company_code) if ex.company_code else None, scenario_id=scenario_id,
                          scope="macro" if is_macro else "company", metric=ex.metric, period=ex.period if not is_macro else (doc.event_date or "")[:10] or None,
                          value=ex.value, unit=ex.unit, polarity=ex.polarity, claim_type="fact",
                          statement=build_statement(ex.company_code, ex.metric, ex.period if not is_macro else (doc.event_date or "")[:10], ex.value, ex.unit),
                          status="uncertain", entailment="uncertain", available_at=doc.available_at, extractor="rule-1.0",
                          details={**ex.details, "hedged": ex.hedged, "document_id": doc.id, "source_type": doc.source_type})
                c.citations.append(ClaimCitation(passage_id=p.id, quote=ex.quote, char_start=ex.q_start, char_end=ex.q_end))
                db.add(c)
                n += 1
    db.flush()
    return n


def verify_dataset_claims(db: Session, ds: Dataset, scenario_id: str | None = None) -> dict:
    q = select(Claim).where(Claim.dataset_id == ds.id, Claim.formula.is_(None))
    q = q.where(Claim.scenario_id == scenario_id) if scenario_id else q.where(Claim.scenario_id.is_(None))
    stats: dict[str, int] = {}
    for c in db.scalars(q):
        s = verify_claim(db, c, ds)
        stats[s] = stats.get(s, 0) + 1
    db.flush()
    return stats


def derive_growth_claims(db: Session, ds: Dataset) -> int:
    """Revenue YoY growth = (current / prior-year comparative - 1) * 100, from the same verified citation sentence."""
    n = 0
    cur_claims = db.scalars(select(Claim).where(Claim.dataset_id == ds.id, Claim.metric == "revenue", Claim.status == "verified", Claim.scenario_id.is_(None))).all()
    for cur in cur_claims:
        prior = db.scalars(select(Claim).where(Claim.dataset_id == ds.id, Claim.metric == "revenue_prior_year_comparative", Claim.company_id == cur.company_id,
                                               Claim.period == cur.period, Claim.status == "verified", Claim.details["document_id"].as_string() == cur.details.get("document_id"))).first()
        if not prior or not prior.value:
            continue
        cid = claim_id("derived", cur.id, prior.id, "revenue_growth_yoy")
        if db.get(Claim, cid):
            continue
        val = evaluate_formula("(a / b - 1) * 100", [cur.value, prior.value])
        comp = db.get(Company, cur.company_id)
        d = Claim(id=cid, dataset_id=ds.id, company_id=cur.company_id, scope="company", metric="revenue_growth_yoy", period=cur.period, value=val, unit="pct",
                  polarity="positive" if (val or 0) > 0 else "negative", claim_type="fact",
                  statement=f"{comp.code} revenue growth year on year for {cur.period}: {val:.1f}% (derived)", status="uncertain",
                  formula="(a / b - 1) * 100", input_claim_ids=[cur.id, prior.id], available_at=cur.available_at, extractor="derived-1.0",
                  details={"inputs": {"a": cur.id, "b": prior.id}, "document_id": cur.details.get("document_id")})
        db.add(d)
        db.flush()
        verify_derived(db, d)
        n += 1
    db.flush()
    return n


def detect_contradictions(db: Session, ds: Dataset, tier_of) -> int:
    """Same entity + metric + period with materially different values across documents."""
    db.execute(delete(Contradiction).where(Contradiction.dataset_id == ds.id))
    claims = db.scalars(select(Claim).where(Claim.dataset_id == ds.id, Claim.value.is_not(None), Claim.formula.is_(None), Claim.scenario_id.is_(None),
                                            Claim.status.in_(["verified", "uncertain"]))).all()
    groups: dict[tuple, list[Claim]] = {}
    for c in claims:
        if c.period is None:
            continue
        groups.setdefault((c.company_id, c.metric, c.period, c.unit), []).append(c)
    n = 0
    for (_cid, metric, period, _u), cs in groups.items():
        for i in range(len(cs)):
            for j in range(i + 1, len(cs)):
                a, b = cs[i], cs[j]
                if a.details.get("document_id") == b.details.get("document_id"):
                    continue
                if abs((a.value or 0) - (b.value or 0)) <= 0.005 * max(abs(a.value or 0), abs(b.value or 0), 1e-9):
                    continue
                ta, tb = tier_of(a.details.get("source_type")), tier_of(b.details.get("source_type"))
                if ta[1] > tb[1]:
                    loser, winner = b, a
                elif tb[1] > ta[1]:
                    loser, winner = a, b
                else:
                    loser, winner = None, None
                known_at = max(a.available_at or "", b.available_at or "")
                if loser is not None:
                    loser.status = "contradicted"
                    loser.details = {**loser.details, "contradicted_by": winner.id, "contradiction_known_at": known_at}
                    resolution = f"Higher-provenance source ({tier_of(winner.details.get('source_type'))[0]}) retained; {loser.id} marked contradicted"
                else:
                    for c in (a, b):
                        c.status = "contradicted"
                        c.details = {**c.details, "contradiction_known_at": known_at}
                    resolution = "Equal provenance: both claims marked contradicted (unresolved)"
                db.add(Contradiction(dataset_id=ds.id, claim_a=a.id, claim_b=b.id, metric=metric, period=period, resolution=resolution,
                                     details={"values": [a.value, b.value], "known_at": known_at}))
                n += 1
    db.flush()
    return n


def corroborate(db: Session, ds: Dataset, tier_of) -> int:
    """Mark secondary-source numeric claims that match a primary-source claim as corroborated (independent source)."""
    n = 0
    claims = db.scalars(select(Claim).where(Claim.dataset_id == ds.id, Claim.value.is_not(None), Claim.formula.is_(None), Claim.scenario_id.is_(None))).all()
    primary: dict[tuple, list[Claim]] = {}
    for c in claims:
        if tier_of(c.details.get("source_type"))[0] == "primary" and c.status == "verified":
            primary.setdefault((c.company_id, c.metric, c.period, c.unit), []).append(c)
    for c in claims:
        if tier_of(c.details.get("source_type"))[0] == "primary" or c.status != "verified":
            continue
        matches = [p for p in primary.get((c.company_id, c.metric, c.period, c.unit), []) if abs((p.value or 0) - (c.value or 0)) <= 0.005 * max(abs(p.value or 0), 1e-9)]
        if matches:
            first = min(matches, key=lambda m: m.available_at or "")
            c.details = {**c.details, "corroborated_by": [m.id for m in matches], "corroborated_at": max(c.available_at or "", first.available_at or "")}
            n += 1
    db.flush()
    return n


# ----------------------------------------------------------------------------------------------
# price-table evidence (quantitative claims cite exact dataset rows)


def ensure_price_passages(db: Session, ds: Dataset, code: str, sessions: list[str]) -> dict[str, str]:
    """Create (idempotently) a price-table document per company and one passage per cited session row."""
    comp = db.scalars(select(Company).where(Company.dataset_id == ds.id, Company.code == code)).first()
    if comp is None:
        return {}
    doc_id = f"{ds.id}:prices:{code}"[:78]
    doc = db.get(Document, doc_id)
    if doc is None:
        doc = Document(id=doc_id, dataset_id=ds.id, company_id=comp.id if comp.kind == "equity" else None, source_type="price_table",
                       source_name="Dataset price file (server-indexed rows)", title=f"{code} price history", event_date=None,
                       available_at=None, hash="", raw_text="", clean_text="", meta={"virtual": True, "company_code": code}, firewall_status="verified")
        db.add(doc)
        db.flush()
    out: dict[str, str] = {}
    rows = db.execute(select(Price).where(Price.company_id == comp.id, Price.session.in_(sessions))).scalars().all()
    for r in rows:
        pid = f"{doc_id}#{r.session}"
        if db.get(Passage, pid) is None:
            vol = f"{r.volume:,.0f}" if r.volume is not None else "n/a"
            text = f"{code} session {r.session}: close {r.close:,.2f}; volume {vol} (dataset row {r.source_row})"
            db.add(Passage(id=pid, document_id=doc_id, ordinal=r.session_index, locator=f"row {r.source_row} / session {r.session}",
                           char_start=0, char_end=len(text), text=text, hash=hashlib.sha256(text.encode()).hexdigest()))
        out[r.session] = pid
    db.flush()
    return out
