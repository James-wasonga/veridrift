from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Company, Document
from app.routers.deps import not_found

router = APIRouter(prefix="/documents", tags=["documents"])


def document_dict(db: Session, d: Document, include_text: bool = True) -> dict:
    comp = db.get(Company, d.company_id) if d.company_id else None
    out = {
        "id": d.id, "dataset_id": d.dataset_id, "company_code": comp.code if comp else None, "source_type": d.source_type,
        "source_name": d.source_name, "title": d.title, "event_date": d.event_date, "available_at": d.available_at, "hash": d.hash,
        "origin_file": d.origin_file, "firewall_status": d.firewall_status, "scenario_id": d.scenario_id,
        "meta": {k: v for k, v in (d.meta or {}).items() if k != "fields"},
    }
    if include_text:
        # Raw text is untrusted: returned as data, rendered escaped by the client, never interpreted.
        out["raw_text"] = d.raw_text
        out["clean_text"] = d.clean_text
    return out


@router.get("/{doc_id}")
def get_document(doc_id: str, db: Session = Depends(get_db)) -> dict:
    d = db.get(Document, doc_id)
    if not d:
        raise not_found("Document")
    return document_dict(db, d)


@router.get("/{doc_id}/passages")
def get_passages(doc_id: str, db: Session = Depends(get_db)) -> dict:
    d = db.get(Document, doc_id)
    if not d:
        raise not_found("Document")
    return {
        "document": document_dict(db, d, include_text=False),
        "items": [{"id": p.id, "ordinal": p.ordinal, "locator": p.locator, "char_start": p.char_start, "char_end": p.char_end, "text": p.text,
                   "hash": p.hash, "quarantined": p.quarantined, "quarantine_reason": p.quarantine_reason} for p in d.passages],
    }
