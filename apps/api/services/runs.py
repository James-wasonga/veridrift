"""Research runs: persisted jobs executed by the worker in stages with progress + heartbeat.

Stages (later phases plug in forecast / portfolio / ledger):
  bundles -> forecast -> council -> portfolio -> commit
"""
from __future__ import annotations

import hashlib
import json
import logging
import traceback
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import session_factory
from app.models import Company, Dataset, Run, utcnow
from services.asof import validate_as_of

log = logging.getLogger("veridrift.runs")

DEFAULT_CONFIG = {"horizon": 20, "council": True, "council_scope": "all", "portfolio": True}
STAGE_HOOKS: list = []  # (name, weight, fn(db, run, ctx)) registered by later modules
SCENARIO_HOOKS: list = []  # stages for Shock Lab scenario / hypothetical runs
SCENARIO_KINDS = ("scenario", "hypothetical")


def config_hash(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()


def create_run(db: Session, ds: Dataset, as_of: str | None, companies: list[str] | None, config: dict | None, kind: str = "baseline",
               scenario_id: str | None = None, parent_run_id: str | None = None) -> Run:
    as_of = validate_as_of(ds, as_of)
    all_codes = [c for (c,) in db.execute(select(Company.code).where(Company.dataset_id == ds.id, Company.kind == "equity").order_by(Company.code)).all()]
    if companies:
        unknown = sorted(set(companies) - set(all_codes))
        if unknown:
            raise ValueError(f"unknown companies: {unknown[:5]}")
        codes = [c for c in all_codes if c in set(companies)]
    else:
        codes = all_codes
    s = get_settings()
    cfg = {**DEFAULT_CONFIG, **(config or {}), "llm_provider": s.llm_provider if s.llm_configured else "none",
           "llm_model": s.llm_model if s.llm_configured else None, "llm_effort": s.llm_effort, "rebuttal_round": s.llm_rebuttal_round}
    r = Run(id=f"run-{uuid.uuid4().hex[:12]}", dataset_id=ds.id, as_of=as_of, kind=kind, scenario_id=scenario_id, parent_run_id=parent_run_id,
            companies=codes, config=cfg, config_hash=config_hash({**cfg, "as_of": as_of, "companies": codes, "dataset": ds.hash}),
            status="queued", stage="queued", progress=0.0)
    db.add(r)
    db.flush()
    return r


@contextmanager
def _scope():
    s = session_factory()()
    try:
        yield s
    finally:
        s.close()


def claim_next_run() -> str | None:
    """Transactionally claim one queued run (safe with several workers)."""
    with _scope() as db:
        cand = db.scalars(select(Run.id).where(Run.status == "queued").order_by(Run.created_at).limit(5)).all()
        for rid in cand:
            res = db.execute(update(Run).where(Run.id == rid, Run.status == "queued")
                             .values(status="running", stage="starting", started_at=utcnow(), heartbeat_at=utcnow(), attempts=Run.attempts + 1))
            db.commit()
            if res.rowcount == 1:
                return rid
    return None


def recover_stale_runs(max_attempts: int = 3) -> int:
    s = get_settings()
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=s.stale_job_seconds)
    n = 0
    with _scope() as db:
        for r in db.scalars(select(Run).where(Run.status == "running")):
            if r.heartbeat_at is None or r.heartbeat_at < cutoff:
                if (r.attempts or 0) >= max_attempts:
                    r.status, r.error, r.finished_at = "failed", "abandoned after repeated worker interruptions", utcnow()
                else:
                    r.status, r.stage, r.progress = "queued", "requeued after worker restart", 0.0
                n += 1
        db.commit()
    return n


class RunContext(dict):
    pass


def set_progress(db: Session, run: Run, stage: str, progress: float) -> None:
    run.stage, run.progress, run.heartbeat_at = stage, max(0.0, min(1.0, progress)), utcnow()
    db.commit()


def execute_run(run_id: str) -> None:
    """Run every registered stage. Errors are recorded on the run (never swallowed)."""
    from services import pipeline_stages  # noqa: F401  (registers stage hooks)

    with _scope() as db:
        run = db.get(Run, run_id)
        if run is None:
            return
        if run.status != "running":
            run.status, run.started_at, run.attempts = "running", utcnow(), (run.attempts or 0) + 1
        ds = db.get(Dataset, run.dataset_id)
        ctx = RunContext(dataset=ds, summary={})
        hooks = SCENARIO_HOOKS if run.kind in SCENARIO_KINDS else STAGE_HOOKS
        total = sum(w for _n, w, _f in hooks) or 1.0
        done = 0.0
        try:
            for name, weight, fn in hooks:
                set_progress(db, run, name, done / total)
                fn(db, run, ctx, lambda frac, _d=done, _w=weight, _n=name: set_progress(db, run, _n, (_d + _w * frac) / total))
                done += weight
            run.status, run.stage, run.progress, run.finished_at = "completed", "completed", 1.0, utcnow()
            run.summary = ctx["summary"]
            db.commit()
        except Exception as e:  # recorded visibly on the run
            db.rollback()
            run = db.get(Run, run_id)
            run.status, run.error, run.finished_at = "failed", f"{type(e).__name__}: {e}", utcnow()
            run.summary = {**(run.summary or {}), "traceback_tail": traceback.format_exc()[-1500:]}
            if run.kind in SCENARIO_KINDS and run.scenario_id:
                from app.models import Shock

                sh = db.get(Shock, run.scenario_id)
                if sh:
                    sh.status, sh.error = "failed", run.error
            db.commit()
            log.exception("run %s failed", run_id)
