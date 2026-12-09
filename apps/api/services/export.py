"""Machine-readable exports for a run: forecasts, portfolio, citations, run manifest (+ CSV views)."""
from __future__ import annotations

import csv
import io

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AgentOutput,
    Claim,
    ClaimCitation,
    Commitment,
    Company,
    Dataset,
    EvaluationRun,
    Forecast,
    Passage,
    Portfolio,
    Run,
    Shock,
)

FORECAST_COLUMNS = ["company_code", "as_of", "target", "horizon", "probability", "direction", "benchmark", "evidence_ids", "run_id",
                    "status", "ci_low", "ci_high", "uncertainty", "model_version", "exclusion_reason"]


def _label(ds: Dataset) -> str:
    return "SYNTHETIC FIXTURE — not official market analysis" if ds.namespace != "official" else "Official organiser dataset"


def forecasts_export(db: Session, run: Run) -> list[dict]:
    codes = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == run.dataset_id))}
    out = []
    for f in sorted(db.scalars(select(Forecast).where(Forecast.run_id == run.id)), key=lambda f: codes[f.company_id]):
        out.append({"company_code": codes[f.company_id], "as_of": f.as_of, "target": f.target, "horizon": f.horizon, "probability": f.probability,
                    "direction": f.direction, "benchmark": f.benchmark_code, "evidence_ids": f.evidence_ids or [], "run_id": f.run_id, "status": f.status,
                    "ci_low": f.ci_low, "ci_high": f.ci_high, "uncertainty": f.uncertainty, "model_version": f.model_version,
                    "exclusion_reason": f.exclusion_reason, "scenario_note": f.scenario_note or None})
    return out


def portfolio_export(db: Session, run: Run) -> dict | None:
    pf = db.scalars(select(Portfolio).where(Portfolio.run_id == run.id)).first()
    if not pf:
        return None
    codes = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == run.dataset_id))}
    m = dict(pf.metrics or {})
    bt = m.pop("backtest", None)
    if bt and bt.get("equity_curve"):
        bt = {**bt, "equity_curve_points": len(bt["equity_curve"])}
        bt.pop("equity_curve", None)
    return {"portfolio_id": pf.id, "run_id": run.id, "as_of": pf.as_of, "cash": pf.cash, "method": pf.method, "constraints": pf.constraints,
            "checks": pf.checks, "risk_metrics": m, "backtest_summary": bt,
            "weights": [{"company_code": codes[h.company_id], "weight": h.weight, "sector": h.sector, "expected_excess": h.expected_excess,
                         "risk_contribution": h.risk_contribution} for h in sorted(pf.holdings, key=lambda h: -h.weight)],
            "disclosure": "Paper portfolio only. No real trades, brokerage, money or promised returns."}


def citations_export(db: Session, run: Run) -> list[dict]:
    ids: set[str] = set()
    for f in db.scalars(select(Forecast).where(Forecast.run_id == run.id)):
        ids |= set(f.evidence_ids or [])
    for a in db.scalars(select(AgentOutput).where(AgentOutput.run_id == run.id, AgentOutput.valid.is_(True))):
        o = a.structured_output or {}
        for key in ("arguments", "counterarguments", "thesis", "beginner_explanation"):
            for p in o.get(key) or []:
                ids |= set(p.get("claim_ids") or [])
    # include inputs of derived claims so every number traces to a passage
    frontier = set(ids)
    while frontier:
        nxt = set()
        for c in db.scalars(select(Claim).where(Claim.id.in_(list(frontier)))):
            for i in c.input_claim_ids or []:
                if i not in ids:
                    nxt.add(i)
        ids |= nxt
        frontier = nxt
    codes = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == run.dataset_id))}
    out = []
    for c in sorted(db.scalars(select(Claim).where(Claim.id.in_(list(ids)))), key=lambda c: c.id):
        cits = []
        for cc in db.scalars(select(ClaimCitation).where(ClaimCitation.claim_id == c.id)):
            p = db.get(Passage, cc.passage_id)
            cits.append({"document_id": p.document_id if p else None, "passage_id": cc.passage_id, "locator": p.locator if p else None,
                         "quote": cc.quote, "char_start": cc.char_start, "char_end": cc.char_end, "verified": cc.verified,
                         "passage_sha256": p.hash if p else None})
        out.append({"claim_id": c.id, "company_code": codes.get(c.company_id), "metric": c.metric, "period": c.period, "value": c.value, "unit": c.unit,
                    "statement": c.statement, "status": c.status, "available_at": c.available_at, "formula": c.formula,
                    "input_claim_ids": c.input_claim_ids or [], "citations": cits})
    return out


def manifest_export(db: Session, run: Run) -> dict:
    ds = db.get(Dataset, run.dataset_id)
    com = db.scalars(select(Commitment).where(Commitment.ref_id == run.id)).first()
    ev_id = ((run.summary or {}).get("forecast") or {}).get("evaluation_id")
    ev = db.get(EvaluationRun, ev_id) if ev_id else None
    agents = db.scalars(select(AgentOutput).where(AgentOutput.run_id == run.id)).all()
    shock = db.get(Shock, run.scenario_id) if run.scenario_id else None
    return {"label": _label(ds), "run_id": run.id, "kind": run.kind, "parent_run_id": run.parent_run_id, "scenario_id": run.scenario_id,
            "status": run.status, "as_of": run.as_of, "dataset": {"id": ds.id, "name": ds.name, "namespace": ds.namespace, "sha256": ds.hash, "cutoff": ds.cutoff},
            "config": run.config, "config_hash": run.config_hash, "companies": run.companies, "created_at": run.created_at.isoformat() + "Z",
            "finished_at": run.finished_at.isoformat() + "Z" if run.finished_at else None, "summary": run.summary,
            "council": {"mode": run.agents_mode, "calls": len(agents), "valid": sum(1 for a in agents if a.valid),
                        "input_tokens": sum(a.input_tokens or 0 for a in agents), "output_tokens": sum(a.output_tokens or 0 for a in agents),
                        "cost_usd": round(sum(a.cost_usd or 0 for a in agents), 6), "cache_hits": sum(1 for a in agents if a.cache_hit),
                        "latency_ms_total": sum(a.latency_ms or 0 for a in agents)},
            "evaluation_id": ev.id if ev else None, "model_version": ev.model_version if ev else None,
            "commitment": {"seq": com.id, "hash": com.hash, "previous_hash": com.previous_hash, "created_at": com.created_at} if com else None,
            "shock": {"id": shock.id, "mode": shock.mode, "outcome": (shock.decision or {}).get("outcome")} if shock else None}


def run_export(db: Session, run: Run) -> dict:
    return {"manifest": manifest_export(db, run), "forecasts": forecasts_export(db, run), "portfolio": portfolio_export(db, run),
            "citations": citations_export(db, run)}


def forecasts_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FORECAST_COLUMNS, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({**r, "evidence_ids": ";".join(r["evidence_ids"])})
    return buf.getvalue()


def portfolio_csv(pf: dict | None) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["as_of", "company_code", "sector", "weight", "risk_contribution", "max_position", "max_sector", "min_cash", "run_id"])
    if pf:
        c = pf["constraints"]
        for h in pf["weights"]:
            w.writerow([pf["as_of"], h["company_code"], h["sector"], h["weight"], h["risk_contribution"], c["max_position"], c["max_sector"], c["min_cash"], pf["run_id"]])
        w.writerow([pf["as_of"], "CASH", "", pf["cash"], "", c["max_position"], c["max_sector"], c["min_cash"], pf["run_id"]])
    return buf.getvalue()
