"""Plain-dict serializers shared by routers and exports."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Claim, Company, Dataset, Document, FeedItem, Passage, Price, Run


def iso(dt) -> str | None:
    return dt.isoformat() + "Z" if dt else None


def dataset_summary(db: Session, d: Dataset) -> dict:
    counts = {
        "companies": db.scalar(select(func.count()).select_from(Company).where(Company.dataset_id == d.id, Company.kind == "equity")) or 0,
        "price_rows": db.scalar(select(func.count()).select_from(Price).join(Company).where(Company.dataset_id == d.id)) or 0,
        "documents": db.scalar(select(func.count()).select_from(Document).where(Document.dataset_id == d.id, Document.scenario_id.is_(None))) or 0,
        "passages": db.scalar(select(func.count()).select_from(Passage).join(Document).where(Document.dataset_id == d.id, Document.scenario_id.is_(None))) or 0,
        "claims": db.scalar(select(func.count()).select_from(Claim).where(Claim.dataset_id == d.id, Claim.scenario_id.is_(None))) or 0,
        "feed_items": db.scalar(select(func.count()).select_from(FeedItem).where(FeedItem.dataset_id == d.id)) or 0,
    }
    return {
        "id": d.id, "name": d.name, "namespace": d.namespace, "hash": d.hash, "cutoff": d.cutoff,
        "status": d.status, "created_at": iso(d.created_at), "counts": counts,
    }


def run_summary(r: Run) -> dict:
    return {
        "id": r.id, "kind": r.kind, "status": r.status, "stage": r.stage, "progress": round(r.progress or 0.0, 4),
        "as_of": r.as_of, "agents_mode": r.agents_mode, "error": r.error, "created_at": iso(r.created_at),
        "started_at": iso(r.started_at), "finished_at": iso(r.finished_at), "parent_run_id": r.parent_run_id,
        "scenario_id": r.scenario_id, "companies": r.companies or [], "summary": r.summary or {},
        "config": r.config or {}, "config_hash": r.config_hash, "dataset_id": r.dataset_id,
    }
