from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Dataset, FeedItem, Run, Shock
from app.routers.deps import not_found, resolve_dataset
from app.security import AdminDep, JudgeDep
from app.serializers import iso, run_summary
from services.evidence import EVENTS

router = APIRouter(prefix="/shocks", tags=["shock-lab"])
EVENT_NAMES = {e[0]: e[2] for e in EVENTS}


class StructuredEvent(BaseModel):
    type: Literal["rate_change", "price_shock", "company_event"]
    bps: float | None = Field(default=None, ge=-500, le=500)
    pct: float | None = Field(default=None, ge=-90, le=200)
    event: str | None = Field(default=None, max_length=40)
    polarity: Literal["positive", "negative"] | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.type == "rate_change" and self.bps is None:
            raise ValueError("rate_change requires bps")
        if self.type == "price_shock" and self.pct is None:
            raise ValueError("price_shock requires pct")
        if self.type == "company_event":
            if self.event and self.event in EVENT_NAMES and self.polarity is None:
                self.polarity = EVENT_NAMES[self.event]
            if self.polarity is None:
                raise ValueError("company_event requires a known event name or a polarity")
        return self


class ScenarioMeta(BaseModel):
    scenario_ref: str = Field(min_length=1, max_length=80)
    issued_at: str = Field(min_length=1, max_length=40)
    signature: str = Field(min_length=1, max_length=128)


class ShockRequest(BaseModel):
    baseline_run_id: str = Field(max_length=64)
    text: str = Field(min_length=1)
    source_type: str = Field(default="unspecified", max_length=40)
    affected_codes: list[str] = Field(default_factory=list, max_length=50)
    event: StructuredEvent | None = None
    scenario: ScenarioMeta | None = None
    mode: Literal["official", "hypothetical"] = "official"


def shock_dict(sh: Shock, fi: FeedItem | None, run: Run | None) -> dict:
    return {"id": sh.id, "baseline_run_id": sh.baseline_run_id, "scenario_run_id": sh.scenario_run_id, "mode": sh.mode, "status": sh.status,
            "decision": sh.decision, "error": sh.error, "created_at": iso(sh.created_at),
            "feed_item": None if not fi else {"id": fi.id, "content_escaped_note": "untrusted text; render as plain text only", "content": fi.content,
                                              "claimed_source_type": fi.source_type, "provenance": fi.provenance, "status": fi.status},
            "run": run_summary(run) if run else None}


@router.post("", status_code=202)
def submit_shock(req: ShockRequest, db: Session = Depends(get_db), actor: str = JudgeDep) -> dict:
    from services.shock import create_shock

    s = get_settings()
    if len(req.text) > s.max_feed_item_chars:
        raise HTTPException(status_code=413, detail={"code": "too_large", "message": f"Feed item exceeds {s.max_feed_item_chars} characters."})
    base = db.get(Run, req.baseline_run_id)
    if not base:
        raise not_found("Baseline run")
    if base.kind != "baseline" or base.status != "completed":
        raise HTTPException(status_code=409, detail={"code": "baseline_not_ready", "message": "Shocks require a completed baseline run."})
    try:
        sh = create_shock(db, base, req.text, req.source_type, req.affected_codes, req.event.model_dump(exclude_none=True) if req.event else None,
                          req.scenario.model_dump() if req.scenario else None, req.mode, actor)
    except ValueError as e:
        raise HTTPException(status_code=422, detail={"code": "invalid_shock", "message": str(e)}) from e
    db.commit()
    return shock_dict(sh, db.get(FeedItem, sh.feed_item_id), db.get(Run, sh.scenario_run_id))


@router.get("")
def list_shocks(baseline_run_id: str | None = None, limit: int = Query(30, ge=1, le=200), ds: Dataset = Depends(resolve_dataset),
                db: Session = Depends(get_db)) -> dict:
    q = select(Shock).join(Run, Run.id == Shock.baseline_run_id).where(Run.dataset_id == ds.id)
    if baseline_run_id:
        q = q.where(Shock.baseline_run_id == baseline_run_id)
    rows = db.scalars(q.order_by(Shock.created_at.desc()).limit(limit)).all()
    return {"items": [shock_dict(s, db.get(FeedItem, s.feed_item_id), db.get(Run, s.scenario_run_id) if s.scenario_run_id else None) for s in rows]}


@router.get("/{shock_id}")
def get_shock(shock_id: str, db: Session = Depends(get_db)) -> dict:
    sh = db.get(Shock, shock_id)
    if not sh:
        raise not_found("Shock")
    return shock_dict(sh, db.get(FeedItem, sh.feed_item_id), db.get(Run, sh.scenario_run_id) if sh.scenario_run_id else None)


@router.get("/{shock_id}/comparison")
def shock_comparison(shock_id: str, db: Session = Depends(get_db)) -> dict:
    sh = db.get(Shock, shock_id)
    if not sh:
        raise not_found("Shock")
    if not sh.comparison:
        raise HTTPException(status_code=409, detail={"code": "not_ready", "message": f"Shock is {sh.status}; comparison not available yet."})
    return sh.comparison


class SignRequest(BaseModel):
    text: str = Field(min_length=1)
    affected_codes: list[str] = Field(default_factory=list, max_length=50)
    event: StructuredEvent | None = None
    scenario_ref: str = Field(min_length=1, max_length=80)
    issued_at: str = Field(min_length=1, max_length=40)


@router.post("/sign")
def sign(req: SignRequest, actor: str = AdminDep) -> dict:
    """Organiser/admin tool: sign scenario metadata so the Shock Lab can authenticate it (judges cannot call this when auth is on)."""
    from services.shock import sign_scenario

    key = get_settings().effective_signing_key
    if not key:
        raise HTTPException(status_code=503, detail={"code": "signing_unavailable", "message": "SCENARIO_SIGNING_KEY is not configured."})
    ev = req.event.model_dump(exclude_none=True) if req.event else None
    return {"scenario_ref": req.scenario_ref, "issued_at": req.issued_at,
            "signature": sign_scenario(key, req.text, req.affected_codes, ev, req.scenario_ref, req.issued_at)}
