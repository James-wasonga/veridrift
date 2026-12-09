from __future__ import annotations

from collections import Counter
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Company, Dataset, Document, FirewallDecision
from app.routers.deps import resolve_dataset
from app.security import JudgeDep
from services.firewall import FIREWALL_VERSION, screen_text, tier_of
from services.firewall_eval import evaluate_firewall

router = APIRouter(prefix="/firewall", tags=["firewall"])


def decision_dict(fd: FirewallDecision, doc: Document | None, code: str | None) -> dict:
    return {"id": fd.id, "item_type": fd.item_type, "item_id": fd.item_id, "status": fd.status, "trust_score": fd.score,
            "reason_codes": fd.reason_codes, "details": fd.details, "cluster_id": fd.cluster_id, "version": fd.version,
            "created_at": fd.created_at.isoformat() + "Z" if fd.created_at else None,
            "document": {"title": doc.title, "source_type": doc.source_type, "source_name": doc.source_name, "available_at": doc.available_at,
                         "company_code": code, "scenario_id": doc.scenario_id,
                         # untrusted raw text is returned as data; the client renders it escaped
                         "raw_text": doc.raw_text[:4000], "clean_text": doc.clean_text[:4000]} if doc else None}


@router.get("/decisions")
def decisions(status: str | None = None, reason: str | None = None, scenario: bool = False, limit: int = Query(50, ge=1, le=300), offset: int = Query(0, ge=0),
              ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    q = select(FirewallDecision, Document).join(Document, Document.id == FirewallDecision.item_id, isouter=True).where(FirewallDecision.dataset_id == ds.id)
    q = q.where(Document.scenario_id.is_not(None)) if scenario else q.where(Document.scenario_id.is_(None))
    if status:
        q = q.where(FirewallDecision.status == status)
    rows = db.execute(q.order_by(FirewallDecision.created_at.desc(), FirewallDecision.id.desc())).all()
    if reason:
        rows = [r for r in rows if reason in (r[0].reason_codes or [])]
    codes = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    page = rows[offset: offset + limit]
    return {"total": len(rows), "limit": limit, "offset": offset,
            "items": [decision_dict(fd, d, codes.get(d.company_id) if d else None) for fd, d in page]}


@router.get("/summary")
def summary(ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    rows = db.execute(select(FirewallDecision, Document.source_type).join(Document, Document.id == FirewallDecision.item_id)
                      .where(FirewallDecision.dataset_id == ds.id, Document.scenario_id.is_(None))).all()
    by_status = Counter(fd.status for fd, _ in rows)
    by_reason = Counter(r for fd, _ in rows for r in (fd.reason_codes or []))
    by_type: dict[str, Counter] = {}
    for fd, st in rows:
        by_type.setdefault(st, Counter())[fd.status] += 1
    clusters: dict[str, dict] = {}
    for fd, _ in rows:
        c = (fd.details or {}).get("cluster")
        if c and fd.cluster_id:
            e = clusters.setdefault(fd.cluster_id, {**{k: v for k, v in c.items() if k != "members"}, "items": []})
            e["items"].append(fd.item_id)
    quarantined_passages = db.scalar(select(func.count()).select_from(Document).where(Document.dataset_id == ds.id, Document.firewall_status == "quarantined"))
    return {"version": FIREWALL_VERSION, "total": len(rows), "by_status": dict(by_status), "by_reason": dict(by_reason.most_common()),
            "by_source_type": {k: dict(v) for k, v in by_type.items()}, "quarantined_documents": quarantined_passages,
            "clusters": sorted(clusters.values(), key=lambda c: (not c.get("coordinated"), -c.get("size", 0)))[:60]}


@router.get("/evaluation")
def evaluation(ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    return evaluate_firewall(db, ds, Path(get_settings().fixture_dir))


class ScreenRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    source_type: str = Field(default="judge_submission", max_length=40)


@router.post("/screen")
def screen(req: ScreenRequest, _actor: str = JudgeDep) -> dict:
    """Dry-run content-safety screen (not persisted, never affects forecasts)."""
    rep = screen_text(req.text, max_chars=get_settings().max_feed_item_chars)
    tier, trust = tier_of(req.source_type)
    return {"instruction_score": rep.instruction_score, "would_quarantine": rep.quarantine, "hits": rep.hits, "hidden_segments": rep.hidden,
            "zero_width_characters": rep.zero_width, "provenance_tier": tier, "base_trust": trust,
            "note": "Content-safety stage only. Corroboration and contradiction checks run when an item is submitted to the Shock Lab."}
