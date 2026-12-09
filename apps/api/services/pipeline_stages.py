"""Registers the run stages in order. Each stage: fn(db, run, ctx, progress_cb)."""
from __future__ import annotations

from sqlalchemy import select

from app.models import Company
from services import runs
from services.agents import run_council
from services.bundle import build_bundle


def stage_bundles(db, run, ctx, progress):
    ds = ctx["dataset"]
    ctx["bundles"] = {}
    for i, code in enumerate(run.companies):
        ctx["bundles"][code] = build_bundle(db, ds, code, run.as_of, run.scenario_id, extra_features=ctx.get("features", {}).get(code))
        progress((i + 1) / len(run.companies))
    db.commit()
    ctx["summary"]["evidence"] = {"companies": len(ctx["bundles"]), "verified_claims": sum(len(b["claims"]) for b in ctx["bundles"].values())}


def stage_council(db, run, ctx, progress):
    if not run.config.get("council", True):
        ctx["summary"]["council"] = {"skipped": True}
        return
    from contextlib import contextmanager

    from app.db import session_factory

    @contextmanager
    def factory():
        s = session_factory()()
        try:
            yield s
        finally:
            s.close()

    ids = {c.code: c.id for c in db.scalars(select(Company).where(Company.dataset_id == run.dataset_id))}
    modes, cost, tin, tout, fails = set(), 0.0, 0, 0, 0
    ctx["council"] = {}
    for i, code in enumerate(run.companies):
        res = run_council(db, factory, run.id, ids[code], ctx["bundles"][code])
        db.commit()
        ctx["council"][code] = res
        modes.add(res["mode"])
        cost += res["cost_usd"]
        tin += res["tokens"]["input"]
        tout += res["tokens"]["output"]
        fails += res["failures"]
        progress((i + 1) / len(run.companies))
    mode = modes.pop() if len(modes) == 1 else "mixed"
    run.agents_mode = mode
    ctx["summary"]["council"] = {"mode": mode, "input_tokens": tin, "output_tokens": tout, "cost_usd": round(cost, 4), "failed_calls": fails}


from services.forecast_stage import stage_forecast, stage_link_evidence  # noqa: E402
from services.portfolio_stage import stage_portfolio  # noqa: E402

runs.STAGE_HOOKS[:] = [
    ("calibrated forecast", 2.0, stage_forecast),
    ("evidence bundles", 1.0, stage_bundles),
    ("linking forecast evidence", 0.2, stage_link_evidence),
    ("research council", 6.0, stage_council),
    ("risk governor", 1.5, stage_portfolio),
]
