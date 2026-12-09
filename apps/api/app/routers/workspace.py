from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Dataset, Run
from app.routers.health import health
from app.serializers import dataset_summary, run_summary

router = APIRouter(tags=["workspace"])


def active_dataset(db: Session) -> Dataset | None:
    """Official data takes precedence over the synthetic fixture whenever it has been imported."""
    for ns in ("official", "synthetic"):
        d = db.scalars(select(Dataset).where(Dataset.namespace == ns, Dataset.status == "ready").order_by(Dataset.created_at.desc())).first()
        if d:
            return d
    return None


@router.get("/workspace")
def workspace(db: Session = Depends(get_db)) -> dict:
    d = active_dataset(db)
    latest = latest_done = None
    if d:
        latest = db.scalars(select(Run).where(Run.dataset_id == d.id, Run.kind == "baseline").order_by(Run.created_at.desc())).first()
        latest_done = db.scalars(
            select(Run).where(Run.dataset_id == d.id, Run.kind == "baseline", Run.status == "completed").order_by(Run.created_at.desc())
        ).first()
    return {
        "health": health(db),
        "dataset": dataset_summary(db, d) if d else None,
        "latest_run": run_summary(latest) if latest else None,
        "latest_completed_run": run_summary(latest_done) if latest_done else None,
    }
