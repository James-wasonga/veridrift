"""Frozen, as-of evidence bundle shared by every council agent for one company.

Contents (all available at as_of):
  * verified document claims (most recent periods per metric), verified events, macro claims
  * quantitative claims computed from dataset price rows; each cites the exact start/end row passages
    and is verified by server-side recomputation
  * firewall flags for the company (IDs + reason codes; untrusted text is never presented as fact)
The bundle hash is part of the agent cache key, so any evidence change invalidates cached outputs.
"""
from __future__ import annotations

import hashlib
import json
import math

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Claim, ClaimCitation, Company, Dataset, Document, FirewallDecision, Price
from services.asof import claim_filter, end_of_day
from services.evidence import ensure_price_passages, fmt_value
from services.features import FEATURE_LABEL

QUANT_VERSION = "quant-1.0"
MAX_PER_METRIC = 3


def _claim_usable(c: Claim, as_of: str) -> bool:
    """Verified and knowable at as_of (corroboration time for secondary sources)."""
    eod = end_of_day(as_of)
    if c.status != "verified":
        return False
    if (c.available_at or "") > eod:
        return False
    corr_at = (c.details or {}).get("corroborated_at")
    if (c.details or {}).get("source_type") not in (None,) and corr_at and corr_at > eod:
        return False
    return True


def quant_claims(db: Session, ds: Dataset, comp: Company, as_of: str, scenario_id: str | None = None) -> list[Claim]:
    """Create (idempotently) price-derived claims for one company as of a date, citing exact dataset rows."""
    rows = db.execute(select(Price.session, Price.close, Price.volume).where(Price.company_id == comp.id, Price.session <= as_of)
                      .order_by(Price.session_index.desc()).limit(61)).all()
    rows = rows[::-1]
    if len(rows) < 21:
        return []
    out: list[Claim] = []
    eod = end_of_day(as_of)
    specs = []
    for n in (5, 20, 60):
        if len(rows) > n:
            s, e = rows[-1 - n], rows[-1]
            specs.append((f"quant:mom_{n}", (e[1] / s[1] - 1) * 100, "pct", [s, e], "(close_end / close_start - 1) * 100",
                          f"{comp.code} price change over {n} sessions to {e[0]}"))
    closes = pd.Series([r[1] for r in rows[-21:]])
    vol20 = float(closes.pct_change().dropna().std() * 100)
    specs.append(("quant:vol_20", vol20, "pct", [rows[-21], rows[-1]], "stdev(daily close returns over the window) * 100",
                  f"{comp.code} 20-session daily return volatility to {rows[-1][0]}"))
    hi_row = max(rows[-60:], key=lambda r: r[1])
    dd = (rows[-1][1] / hi_row[1] - 1) * 100
    specs.append(("quant:dd_60", dd, "pct", [hi_row, rows[-1]], "(close_end / close_start - 1) * 100",
                  f"{comp.code} distance from 60-session high ({hi_row[0]}) to {rows[-1][0]}"))
    sessions = sorted({r[0] for spec in specs for r in spec[3]})
    pmap = ensure_price_passages(db, ds, comp.code, sessions)
    for metric, value, unit, cite_rows, formula, label in specs:
        if value is None or not math.isfinite(value):
            continue
        cid = "CLQ-" + hashlib.sha1(f"{ds.id}|{comp.code}|{as_of}|{metric}|{scenario_id}".encode()).hexdigest()[:14]
        c = db.get(Claim, cid)
        if c is None:
            c = Claim(id=cid, dataset_id=ds.id, company_id=comp.id, scenario_id=None, scope="company", metric=metric, period=f"to {rows[-1][0]}",
                      value=round(value, 4), unit=unit, polarity="positive" if value > 0 else ("negative" if value < 0 else "neutral"), claim_type="fact",
                      statement=f"{label}: {fmt_value(value, unit) if unit != 'pct' else f'{value:+.2f}%'}", status="uncertain", entailment="uncertain",
                      formula=formula, input_claim_ids=[], available_at=eod, extractor=QUANT_VERSION,
                      details={"window": [cite_rows[0][0], cite_rows[-1][0]], "as_of": as_of, "label": FEATURE_LABEL.get(metric[6:], metric)})
            for r in cite_rows:
                pid = pmap.get(r[0])
                if pid:
                    from app.models import Passage

                    p = db.get(Passage, pid)
                    c.citations.append(ClaimCitation(passage_id=pid, quote=p.text, char_start=0, char_end=len(p.text)))
            db.add(c)
            db.flush()
            verify_quant_claim(db, ds, comp, c)
        out.append(c)
    db.flush()
    return out


def verify_quant_claim(db: Session, ds: Dataset, comp: Company, c: Claim) -> str:
    """Recompute from dataset rows; verify each cited price passage independently."""
    from services.evidence import verify_citation

    cits_ok = all(verify_citation(db, c, ct, ds)["ok"] for ct in c.citations)
    for ct in c.citations:
        ct.verified = cits_ok
    w0, w1 = c.details["window"]
    prices = db.execute(select(Price.session, Price.close).where(Price.company_id == comp.id, Price.session >= w0, Price.session <= w1)
                        .order_by(Price.session_index)).all()
    recomputed = None
    if c.metric == "quant:vol_20":
        recomputed = float(pd.Series([p[1] for p in prices]).pct_change().dropna().std() * 100)
    elif prices:
        recomputed = (prices[-1][1] / prices[0][1] - 1) * 100
    ok = cits_ok and recomputed is not None and abs(recomputed - (c.value or 0)) < 1e-3
    c.status, c.entailment = ("verified", "supported") if ok else ("rejected", "contradicted")
    c.details = {**c.details, "recomputed": recomputed}
    return c.status


def _claim_brief(c: Claim, code: str | None) -> dict:
    return {"id": c.id, "company": code, "metric": c.metric, "period": c.period, "value": c.value, "unit": c.unit, "statement": c.statement,
            "type": c.claim_type, "polarity": c.polarity, "available_at": c.available_at, "formula": c.formula,
            "source_type": (c.details or {}).get("source_type") or ("dataset price rows" if c.metric.startswith("quant:") else "derived")}


def build_bundle(db: Session, ds: Dataset, code: str, as_of: str, scenario_id: str | None = None, extra_features: dict | None = None) -> dict:
    comp = db.scalars(select(Company).where(Company.dataset_id == ds.id, Company.code == code)).first()
    claims = db.scalars(select(Claim).where(claim_filter(ds, as_of, scenario_id), Claim.company_id == comp.id, ~Claim.metric.like("quant:%"))
                        .order_by(Claim.available_at.desc())).all()
    picked: list[Claim] = []
    per_metric: dict[str, int] = {}
    for c in claims:
        if not _claim_usable(c, as_of):
            continue
        k = c.metric
        lim = 4 if k.startswith("event:") else MAX_PER_METRIC
        if per_metric.get(k, 0) >= lim or k.endswith("_prior_year_comparative"):
            continue
        per_metric[k] = per_metric.get(k, 0) + 1
        picked.append(c)
    macro = [c for c in db.scalars(select(Claim).where(claim_filter(ds, as_of, scenario_id), Claim.scope == "macro").order_by(Claim.available_at.desc()).limit(40))
             if _claim_usable(c, as_of)]
    mpm: dict[str, int] = {}
    macro_pick = []
    for c in macro:
        if mpm.get(c.metric, 0) < 3:
            mpm[c.metric] = mpm.get(c.metric, 0) + 1
            macro_pick.append(c)
    quant = [q for q in quant_claims(db, ds, comp, as_of, scenario_id) if q.status == "verified"]
    eod = end_of_day(as_of)
    flags = db.execute(select(FirewallDecision, Document).join(Document, Document.id == FirewallDecision.item_id)
                       .where(Document.company_id == comp.id, Document.available_at <= eod, FirewallDecision.status != "verified",
                              (Document.scenario_id.is_(None)) if scenario_id is None else ((Document.scenario_id.is_(None)) | (Document.scenario_id == scenario_id)))
                       .order_by(Document.available_at.desc()).limit(25)).all()
    flag_items = [{"item_id": d.id, "status": fd.status, "reason_codes": fd.reason_codes, "source_type": d.source_type, "available_at": d.available_at,
                   # untrusted excerpt only for non-quarantined items, clearly marked as not-a-fact
                   "untrusted_excerpt": None if fd.status == "quarantined" else d.clean_text[:200]} for fd, d in flags]
    contradictions = [c for c in claims if c.status == "contradicted"][:5]
    bundle = {
        "company": code, "sector": comp.sector or "UNKNOWN", "as_of": as_of, "dataset_id": ds.id, "namespace": ds.namespace,
        "claims": [_claim_brief(c, code) for c in picked + quant],
        "macro_claims": [_claim_brief(c, None) for c in macro_pick],
        "firewall_flags": flag_items,
        "contradicted_claims": [_claim_brief(c, code) | {"contradicted_by": (c.details or {}).get("contradicted_by")} for c in contradictions],
        "numeric_features": extra_features or {},
    }
    bundle["allowed_claim_ids"] = sorted({c["id"] for c in bundle["claims"] + bundle["macro_claims"]})
    bundle["hash"] = hashlib.sha256(json.dumps({k: v for k, v in bundle.items() if k != "hash"}, sort_keys=True, default=str).encode()).hexdigest()
    return bundle
