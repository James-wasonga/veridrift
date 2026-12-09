from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Company, Dataset, EvaluationRun, Forecast
from app.routers.deps import not_found, resolve_dataset
from app.routers.runs import get_run_or_404
from app.serializers import iso

router = APIRouter(tags=["forecasts"])


def forecast_dict(f: Forecast, code: str, sector: str | None = None) -> dict:
    return {"id": f.id, "run_id": f.run_id, "company_code": code, "sector": sector or "UNKNOWN", "as_of": f.as_of, "target": f.target,
            "horizon": f.horizon, "status": f.status, "probability": f.probability,
            "probability_complement": None if f.probability is None else round(1 - f.probability, 6),
            "probability_model_raw": f.probability_model_raw, "uncertainty": f.uncertainty, "ci_low": f.ci_low, "ci_high": f.ci_high,
            "uncertainty_method": f.uncertainty_method, "direction": f.direction, "benchmark": f.benchmark_code, "evidence_ids": f.evidence_ids,
            "features": f.features, "model_version": f.model_version, "exclusion_reason": f.exclusion_reason, "scenario_note": f.scenario_note}


@router.get("/runs/{run_id}/forecasts")
def run_forecasts(run_id: str, db: Session = Depends(get_db)) -> dict:
    r = get_run_or_404(db, run_id)
    comps = {c.id: c for c in db.scalars(select(Company).where(Company.dataset_id == r.dataset_id))}
    rows = db.scalars(select(Forecast).where(Forecast.run_id == run_id)).all()
    items = sorted((forecast_dict(f, comps[f.company_id].code, comps[f.company_id].sector) for f in rows), key=lambda x: x["company_code"])
    return {"run_id": run_id, "as_of": r.as_of, "kind": r.kind, "items": items, "evaluation_id": (r.summary or {}).get("forecast", {}).get("evaluation_id")}


def evaluation_dict(e: EvaluationRun) -> dict:
    return {"id": e.id, "kind": e.kind, "model_version": e.model_version, "split_manifest": e.split_manifest, "metrics": e.metrics,
            "created_at": iso(e.created_at), "dataset_id": e.dataset_id}


@router.get("/evaluations")
def list_evaluations(kind: str | None = None, limit: int = Query(20, ge=1, le=100), ds: Dataset = Depends(resolve_dataset), db: Session = Depends(get_db)) -> dict:
    q = select(EvaluationRun).where(EvaluationRun.dataset_id == ds.id)
    if kind:
        q = q.where(EvaluationRun.kind == kind)
    return {"items": [evaluation_dict(e) for e in db.scalars(q.order_by(EvaluationRun.created_at.desc()).limit(limit))]}


@router.get("/evaluations/{eval_id}")
def get_evaluation(eval_id: str, db: Session = Depends(get_db)) -> dict:
    e = db.get(EvaluationRun, eval_id)
    if not e:
        raise not_found("Evaluation")
    return evaluation_dict(e)


def portfolio_dict(pf, codes: dict[int, str]) -> dict:
    return {"id": pf.id, "run_id": pf.run_id, "as_of": pf.as_of, "cash": pf.cash, "method": pf.method, "constraints": pf.constraints,
            "checks": pf.checks, "metrics": pf.metrics, "explanation": pf.explanation,
            "holdings": sorted(({"company_code": codes.get(h.company_id), "weight": h.weight, "sector": h.sector, "expected_excess": h.expected_excess,
                                 "risk_contribution": h.risk_contribution} for h in pf.holdings), key=lambda x: -x["weight"]),
            "disclosure": "Paper portfolio only. No real trades, no brokerage, no real money, no promised returns."}


@router.get("/runs/{run_id}/portfolio")
def run_portfolio(run_id: str, db: Session = Depends(get_db)) -> dict:
    from app.models import Portfolio

    r = get_run_or_404(db, run_id)
    pf = db.scalars(select(Portfolio).where(Portfolio.run_id == run_id)).first()
    if not pf:
        raise not_found("Portfolio")
    codes = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == r.dataset_id))}
    return portfolio_dict(pf, codes)


@router.get("/runs/{run_id}/export")
def run_export_route(run_id: str, format: str = Query("json", pattern="^(json|forecasts_csv|portfolio_csv)$"), db: Session = Depends(get_db)):
    from fastapi.responses import PlainTextResponse

    from services.export import forecasts_csv, forecasts_export, portfolio_csv, portfolio_export, run_export

    r = get_run_or_404(db, run_id)
    if format == "forecasts_csv":
        return PlainTextResponse(forecasts_csv(forecasts_export(db, r)), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="forecasts_{run_id}.csv"'})
    if format == "portfolio_csv":
        return PlainTextResponse(portfolio_csv(portfolio_export(db, r)), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="portfolio_{run_id}.csv"'})
    return run_export(db, r)


@router.get("/audit")
def audit_log(limit: int = Query(50, ge=1, le=300), db: Session = Depends(get_db)) -> dict:
    from app.models import AuditEvent

    rows = db.scalars(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)).all()
    return {"items": [{"id": a.id, "actor": a.actor, "action": a.action, "target": a.target, "details": a.details, "created_at": iso(a.created_at)} for a in rows]}
