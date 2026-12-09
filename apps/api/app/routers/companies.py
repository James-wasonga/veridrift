from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Company, Dataset, Document, Price
from app.routers.deps import get_company, resolve_dataset
from services.asof import LeakageError, document_filter, validate_as_of

router = APIRouter(prefix="/companies", tags=["companies"])


def sector_of(c: Company) -> str:
    return c.sector or "UNKNOWN"


@router.get("")
def list_companies(ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    comps = db.scalars(select(Company).where(Company.dataset_id == ds.id).order_by(Company.kind, Company.code)).all()
    last = dict(
        db.execute(
            select(Price.company_id, func.max(Price.session_index)).join(Company).where(Company.dataset_id == ds.id).group_by(Price.company_id)
        ).all()
    )
    items = []
    for c in comps:
        row = db.scalars(select(Price).where(Price.company_id == c.id, Price.session_index == last.get(c.id, -1))).first()
        docs = db.scalar(select(func.count()).select_from(Document).where(Document.company_id == c.id, Document.scenario_id.is_(None))) or 0
        items.append({"code": c.code, "kind": c.kind, "sector": sector_of(c), "sector_declared": c.sector is not None,
                      "last_session": row.session if row else None, "last_close": row.close if row else None, "documents": docs})
    return {"dataset_id": ds.id, "items": items, "benchmark": ds.manifest.get("benchmark")}


@router.get("/{code}")
def company_detail(code: str, as_of: str | None = Query(default=None), ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    from fastapi import HTTPException

    c = get_company(db, ds, code)
    try:
        as_of = validate_as_of(ds, as_of)
    except LeakageError as e:
        raise HTTPException(status_code=422, detail={"code": "leakage_guard", "message": str(e)}) from e
    prices = db.execute(
        select(Price.session, Price.close, Price.volume).where(Price.company_id == c.id, Price.session <= as_of).order_by(Price.session_index)
    ).all()
    bench = ds.manifest.get("benchmark", {})
    bench_series = []
    if bench and not bench.get("is_proxy"):
        b = db.scalars(select(Company).where(Company.dataset_id == ds.id, Company.code == bench["code"])).first()
        if b:
            bench_series = [{"session": s, "close": v} for s, v in db.execute(
                select(Price.session, Price.close).where(Price.company_id == b.id, Price.session <= as_of).order_by(Price.session_index)).all()]
    docs = db.scalars(select(Document).where(document_filter(ds, as_of), Document.company_id == c.id).order_by(Document.available_at.desc())).all()
    return {
        "company": {"code": c.code, "kind": c.kind, "sector": sector_of(c), "sector_declared": c.sector is not None},
        "as_of": as_of,
        "prices": [{"session": s, "close": cl, "volume": v} for s, cl, v in prices],
        "benchmark": {**bench, "series": bench_series},
        "documents": [{"id": d.id, "title": d.title, "source_type": d.source_type, "source_name": d.source_name, "available_at": d.available_at,
                       "firewall_status": d.firewall_status} for d in docs],
    }
