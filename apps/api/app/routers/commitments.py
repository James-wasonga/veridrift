"""Forecast Commitment Ledger API. Append-only: there are deliberately no update or delete routes."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Commitment
from services.ledger import LIMITATION, tamper_demo, verify_db

router = APIRouter(prefix="/commitments", tags=["ledger"])


def commitment_dict(c: Commitment, full: bool = False) -> dict:
    d = {"seq": c.id, "record_type": c.record_type, "ref_id": c.ref_id, "previous_hash": c.previous_hash, "hash": c.hash, "created_at": c.created_at}
    if full:
        d["payload"] = json.loads(c.payload)
    return d


@router.get("")
def list_commitments(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500), record_type: str | None = None,
                     db: Session = Depends(get_db)) -> dict:
    q = select(Commitment)
    if record_type:
        q = q.where(Commitment.record_type == record_type)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Commitment.id.desc()).offset(offset).limit(limit)).all()
    return {"total": total, "offset": offset, "items": [commitment_dict(c) for c in rows], "limitation": LIMITATION}


@router.get("/verify")
def verify(db: Session = Depends(get_db)) -> dict:
    return verify_db(db)


@router.get("/tamper-demo")
def tamper(db: Session = Depends(get_db)) -> dict:
    return tamper_demo(db)


@router.get("/manifest")
def manifest(db: Session = Depends(get_db)) -> dict:
    v = verify_db(db)
    rows = db.scalars(select(Commitment).order_by(Commitment.id)).all()
    return {"ledger": "Veridrift Forecast Commitment Ledger", "algorithm": "SHA-256 over canonical JSON envelope (sorted keys, compact)",
            "verification": v, "records": [commitment_dict(c, full=True) for c in rows]}


@router.get("/{seq}")
def get_commitment(seq: int, db: Session = Depends(get_db)) -> dict:
    from app.routers.deps import not_found

    c = db.get(Commitment, seq)
    if not c:
        raise not_found("Commitment")
    return commitment_dict(c, full=True)
