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
    for i, code in enumerate(run.config.get("bundle_companies") or run.companies):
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
    targets = run.config.get("council_companies") or run.companies
    for i, code in enumerate(targets):
        res = run_council(db, factory, run.id, ids[code], ctx["bundles"][code])
        db.commit()
        ctx["council"][code] = res
        modes.add(res["mode"])
        cost += res["cost_usd"]
        tin += res["tokens"]["input"]
        tout += res["tokens"]["output"]
        fails += res["failures"]
        progress((i + 1) / len(targets))
    mode = modes.pop() if len(modes) == 1 else "mixed"
    run.agents_mode = mode
    ctx["summary"]["council"] = {"mode": mode, "input_tokens": tin, "output_tokens": tout, "cost_usd": round(cost, 4), "failed_calls": fails}


from services.forecast_stage import stage_forecast, stage_link_evidence  # noqa: E402
from services.ledger import stage_commit  # noqa: E402
from services.portfolio_stage import stage_portfolio  # noqa: E402

runs.STAGE_HOOKS[:] = [
    ("calibrated forecast", 2.0, stage_forecast),
    ("evidence bundles", 1.0, stage_bundles),
    ("linking forecast evidence", 0.2, stage_link_evidence),
    ("research council", 6.0, stage_council),
    ("risk governor", 1.5, stage_portfolio),
    ("commitment ledger", 0.1, stage_commit),
]

from services.shock import (  # noqa: E402
    stage_shock_bundles,
    stage_shock_commit,
    stage_shock_compare,
    stage_shock_council,
    stage_shock_forecast,
    stage_shock_portfolio,
    stage_shock_screen,
)

runs.SCENARIO_HOOKS[:] = [
    ("firewall screening", 1.0, stage_shock_screen),
    ("scenario forecast", 2.0, stage_shock_forecast),
    ("scenario evidence bundles", 0.5, stage_shock_bundles),
    ("affected-company council", 3.0, stage_shock_council),
    ("scenario portfolio", 1.0, stage_shock_portfolio),
    ("comparison", 0.3, stage_shock_compare),
    ("commitment ledger", 0.1, stage_shock_commit),
]
