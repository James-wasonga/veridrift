from __future__ import annotations

from fastapi import Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Company, Dataset
from app.routers.workspace import active_dataset


def resolve_dataset(dataset_id: str | None = Query(default=None), db: Session = Depends(get_db)) -> Dataset:
    d = db.get(Dataset, dataset_id) if dataset_id else active_dataset(db)
    if not d:
        raise HTTPException(status_code=404, detail={"code": "no_dataset", "message": "No dataset imported. Import the official data or the synthetic fixture first."})
    return d


def get_company(db: Session, ds: Dataset, code: str) -> Company:
    c = db.scalars(select(Company).where(Company.dataset_id == ds.id, Company.code == code)).first()
    if not c:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": f"Company {code} not found in dataset."})
    return c


def not_found(what: str) -> HTTPException:
    return HTTPException(status_code=404, detail={"code": "not_found", "message": f"{what} not found."})


def page_params(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)) -> tuple[int, int]:
    return limit, offset
