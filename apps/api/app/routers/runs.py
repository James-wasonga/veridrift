from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AgentOutput, AuditEvent, Company, Dataset, Run
from app.routers.deps import not_found, resolve_dataset
from app.security import JudgeDep
from app.serializers import iso, run_summary
from services.asof import LeakageError
from services.runs import create_run

router = APIRouter(prefix="/runs", tags=["runs"])


class Constraints(BaseModel):
    max_position: float = Field(0.10, gt=0, le=1)
    max_sector: float = Field(0.25, gt=0, le=1)
    unknown_sector_max: float = Field(0.10, ge=0, le=1)
    min_cash: float = Field(0.10, ge=0, lt=1)
    drawdown_alert: float = Field(0.15, gt=0, le=1)
    transaction_cost_bps: float = Field(15.0, ge=0, le=500)
    risk_aversion: float = Field(4.0, gt=0, le=100)


class RunConfig(BaseModel):
    council: bool = True
    portfolio: bool = True
    backtest: bool = True
    horizon: int = Field(20, ge=5, le=60)
    constraints: Constraints = Constraints()


class RunRequest(BaseModel):
    dataset_id: str | None = None
    as_of: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    companies: list[str] | None = Field(default=None, max_length=500)
    config: RunConfig = RunConfig()


@router.post("", status_code=202)
def start_run(req: RunRequest, db: Session = Depends(get_db), actor: str = JudgeDep) -> dict:
    ds = db.get(Dataset, req.dataset_id) if req.dataset_id else resolve_dataset(None, db)
    if not ds:
        raise not_found("Dataset")
    active = db.scalars(select(Run).where(Run.dataset_id == ds.id, Run.status.in_(["queued", "running"]), Run.kind == "baseline")).first()
    if active:
        raise HTTPException(status_code=409, detail={"code": "run_in_progress", "message": f"Run {active.id} is already {active.status}.", "run_id": active.id})
    try:
        r = create_run(db, ds, req.as_of, req.companies, req.config.model_dump())
    except (LeakageError, ValueError) as e:
        raise HTTPException(status_code=422, detail={"code": "invalid_run", "message": str(e)}) from e
    db.add(AuditEvent(actor=actor, action="run_created", target=r.id, details={"as_of": r.as_of, "companies": len(r.companies)}))
    db.commit()
    return run_summary(r)


@router.get("")
def list_runs(kind: str | None = None, limit: int = Query(30, ge=1, le=200), ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    q = select(Run).where(Run.dataset_id == ds.id)
    if kind:
        q = q.where(Run.kind == kind)
    return {"items": [run_summary(r) for r in db.scalars(q.order_by(Run.created_at.desc()).limit(limit))]}


def get_run_or_404(db: Session, run_id: str) -> Run:
    r = db.get(Run, run_id)
    if not r:
        raise not_found("Run")
    return r


@router.get("/{run_id}")
def get_run(run_id: str, db: Session = Depends(get_db)) -> dict:
    return run_summary(get_run_or_404(db, run_id))


@router.get("/{run_id}/agents")
def run_agents(run_id: str, company: str | None = None, db: Session = Depends(get_db)) -> dict:
    r = get_run_or_404(db, run_id)
    codes = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == r.dataset_id))}
    q = select(AgentOutput).where(AgentOutput.run_id == run_id)
    if company:
        cid = next((k for k, v in codes.items() if v == company), None)
        if cid is None:
            raise not_found("Company")
        q = q.where(AgentOutput.company_id == cid)
    rows = db.scalars(q.order_by(AgentOutput.company_id, AgentOutput.id)).all()
    return {"run_id": run_id, "agents_mode": r.agents_mode, "items": [
        {"id": a.id, "company_code": codes.get(a.company_id), "role": a.role, "round": a.round, "mode": a.mode, "valid": a.valid,
         "output": a.structured_output, "validation_errors": a.validation_errors, "provider": a.provider, "model": a.model,
         "latency_ms": a.latency_ms, "input_tokens": a.input_tokens, "output_tokens": a.output_tokens, "cost_usd": a.cost_usd,
         "cache_hit": a.cache_hit, "attempts": a.attempts, "created_at": iso(a.created_at)} for a in rows]}


@router.post("/{run_id}/replay", status_code=202)
def replay_run(run_id: str, db: Session = Depends(get_db), actor: str = JudgeDep) -> dict:
    """Re-execute a baseline run with the identical dataset, as-of, companies and configuration (reproducibility check)."""
    src = get_run_or_404(db, run_id)
    if src.kind != "baseline":
        raise HTTPException(status_code=422, detail={"code": "not_replayable", "message": "Replay scenario runs by resubmitting the shock."})
    ds = db.get(Dataset, src.dataset_id)
    keep = {k: v for k, v in (src.config or {}).items() if k in ("horizon", "council", "portfolio", "backtest", "constraints", "council_scope")}
    r = create_run(db, ds, src.as_of, src.companies, keep, parent_run_id=src.id)
    db.add(AuditEvent(actor=actor, action="run_replayed", target=r.id, details={"source_run": src.id}))
    db.commit()
    return run_summary(r)


@router.get("/{run_id}/bundle/{code}")
def run_bundle(run_id: str, code: str, db: Session = Depends(get_db)) -> dict:
    from services.bundle import build_bundle

    r = get_run_or_404(db, run_id)
    if code not in (r.companies or []):
        raise not_found("Company in run")
    ds = db.get(Dataset, r.dataset_id)
    b = build_bundle(db, ds, code, r.as_of, r.scenario_id)
    db.commit()
    return b
