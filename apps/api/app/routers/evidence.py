from __future__ import annotations

import re

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Claim, Company, Contradiction, Dataset, Document, FirewallDecision, Passage
from app.routers.deps import not_found, resolve_dataset
from services.firewall import tier_of

router = APIRouter(tags=["evidence"])


def citation_dict(db: Session, cit) -> dict:
    p = db.get(Passage, cit.passage_id)
    d = db.get(Document, p.document_id) if p else None
    return {
        "passage_id": cit.passage_id, "quote": cit.quote, "char_start": cit.char_start, "char_end": cit.char_end, "verified": cit.verified,
        "checks": (cit.check_details or {}).get("checks", {}), "entailment": (cit.check_details or {}).get("entailment"),
        "passage_text": p.text if p else None, "locator": p.locator if p else None, "passage_hash": p.hash if p else None,
        "document": {"id": d.id, "title": d.title, "source_type": d.source_type, "source_name": d.source_name, "available_at": d.available_at,
                     "firewall_status": d.firewall_status, "provenance_tier": tier_of(d.source_type)[0], "origin_file": d.origin_file} if d else None,
    }


def claim_dict(db: Session, c: Claim, full: bool = False, code_map: dict[int, str] | None = None) -> dict:
    code = (code_map or {}).get(c.company_id) if code_map else (db.get(Company, c.company_id).code if c.company_id else None)
    out = {
        "id": c.id, "company_code": code, "scope": c.scope, "metric": c.metric, "period": c.period, "value": c.value, "unit": c.unit,
        "polarity": c.polarity, "claim_type": c.claim_type, "statement": c.statement, "status": c.status, "entailment": c.entailment,
        "available_at": c.available_at, "formula": c.formula, "input_claim_ids": c.input_claim_ids or [], "extractor": c.extractor,
        "hedged": bool((c.details or {}).get("hedged")), "document_id": (c.details or {}).get("document_id"),
        "source_type": (c.details or {}).get("source_type"), "scenario_id": c.scenario_id,
        "corroborated_by": (c.details or {}).get("corroborated_by") or (c.details or {}).get("corroborated_by_documents"),
        "contradicted_by": (c.details or {}).get("contradicted_by"),
    }
    if full:
        out["citations"] = [citation_dict(db, ct) for ct in c.citations]
        out["inputs"] = [claim_dict(db, i, full=True) for i in (db.get(Claim, x) for x in (c.input_claim_ids or [])) if i]
        out["details"] = c.details
        cons = db.scalars(select(Contradiction).where(or_(Contradiction.claim_a == c.id, Contradiction.claim_b == c.id))).all()
        out["contradictions"] = [{"other_claim": db.get(Claim, x.claim_b if x.claim_a == c.id else x.claim_a) and claim_dict(db, db.get(Claim, x.claim_b if x.claim_a == c.id else x.claim_a), full=False),
                                  "resolution": x.resolution, "values": (x.details or {}).get("values")} for x in cons]
    return out


@router.get("/claims")
def list_claims(company: str | None = None, metric: str | None = None, status: str | None = None, q: str | None = Query(None, max_length=200),
                limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0), ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    query = select(Claim).where(Claim.dataset_id == ds.id, Claim.scenario_id.is_(None), ~Claim.metric.like("quant:%"))
    if company:
        cid = db.scalar(select(Company.id).where(Company.dataset_id == ds.id, Company.code == company))
        query = query.where(Claim.company_id == cid)
    if metric:
        query = query.where(Claim.metric == metric)
    if status:
        query = query.where(Claim.status == status)
    if q:
        query = query.where(Claim.statement.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Claim.available_at.desc(), Claim.id).limit(limit).offset(offset)).all()
    code_map = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    metrics = [m for (m,) in db.execute(select(Claim.metric).where(Claim.dataset_id == ds.id).distinct()).all() if not m.startswith("quant:")]
    return {"total": total, "limit": limit, "offset": offset, "items": [claim_dict(db, c, code_map=code_map) for c in rows], "metrics": sorted(metrics)}


@router.get("/claims/{claim_id}")
def get_claim(claim_id: str, db: Session = Depends(get_db)) -> dict:
    c = db.get(Claim, claim_id)
    if not c:
        raise not_found("Claim")
    return claim_dict(db, c, full=True)


@router.get("/contradictions")
def list_contradictions(ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Contradiction).where(Contradiction.dataset_id == ds.id)).all()
    return {"items": [{"id": r.id, "metric": r.metric, "period": r.period, "resolution": r.resolution, "values": (r.details or {}).get("values"),
                       "claim_a": claim_dict(db, db.get(Claim, r.claim_a), full=True), "claim_b": claim_dict(db, db.get(Claim, r.claim_b), full=True)} for r in rows]}


FTS_SAFE = re.compile(r"[^\w\s-]", re.U)


@router.get("/evidence/search")
def search(q: str = Query(..., min_length=2, max_length=200), company: str | None = None, source_type: str | None = None,
           limit: int = Query(30, ge=1, le=100), ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    terms = [t for t in FTS_SAFE.sub(" ", q).split() if t]
    if not terms:
        return {"items": [], "total": 0}
    if db.bind.dialect.name == "sqlite":
        match = " ".join(f'"{t}"' for t in terms)  # quoted terms: user text is never FTS syntax
        ids = [r[0] for r in db.execute(text("SELECT passage_id FROM passages_fts WHERE passages_fts MATCH :m AND dataset_id = :d ORDER BY rank LIMIT 400"),
                                        {"m": match, "d": ds.id}).all()]
        rows = db.execute(select(Passage, Document).join(Document).where(Passage.id.in_(ids))).all() if ids else []
        order = {pid: i for i, pid in enumerate(ids)}
        rows.sort(key=lambda r: order.get(r[0].id, 0))
    else:
        cond = [Passage.text.ilike(f"%{t}%") for t in terms]
        rows = db.execute(select(Passage, Document).join(Document).where(Document.dataset_id == ds.id, *cond).limit(400)).all()
    code_map = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    items = []
    for p, d in rows:
        if d.scenario_id is not None:
            continue
        if company and code_map.get(d.company_id) != company:
            continue
        if source_type and d.source_type != source_type:
            continue
        items.append({"passage_id": p.id, "text": p.text, "locator": p.locator, "quarantined": p.quarantined,
                      "document": {"id": d.id, "title": d.title, "source_type": d.source_type, "available_at": d.available_at,
                                   "firewall_status": d.firewall_status, "company_code": code_map.get(d.company_id), "provenance_tier": tier_of(d.source_type)[0]}})
        if len(items) >= limit:
            break
    return {"items": items, "total": len(items), "terms": terms}


@router.get("/documents")
def list_documents(company: str | None = None, source_type: str | None = None, firewall_status: str | None = None, q: str | None = Query(None, max_length=200),
                   limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    query = select(Document).where(Document.dataset_id == ds.id, Document.scenario_id.is_(None), Document.source_type != "price_table")
    code_map = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    if company:
        query = query.where(Document.company_id == next((k for k, v in code_map.items() if v == company), -1))
    if source_type:
        query = query.where(Document.source_type == source_type)
    if firewall_status:
        query = query.where(Document.firewall_status == firewall_status)
    if q:
        query = query.where(or_(Document.title.ilike(f"%{q}%"), Document.clean_text.ilike(f"%{q}%")))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(Document.available_at.desc()).limit(limit).offset(offset)).all()
    reasons = {f.item_id: f.reason_codes for f in db.scalars(select(FirewallDecision).where(FirewallDecision.item_id.in_([r.id for r in rows])))}
    types = [t for (t,) in db.execute(select(Document.source_type).where(Document.dataset_id == ds.id, Document.scenario_id.is_(None),
                                                                         Document.source_type != "price_table").distinct()).all()]
    return {"total": total, "limit": limit, "offset": offset, "source_types": sorted(types),
            "items": [{"id": d.id, "title": d.title, "company_code": code_map.get(d.company_id), "source_type": d.source_type, "source_name": d.source_name,
                       "available_at": d.available_at, "firewall_status": d.firewall_status, "reason_codes": reasons.get(d.id, []),
                       "provenance_tier": tier_of(d.source_type)[0], "preview": d.clean_text[:220]} for d in rows]}
