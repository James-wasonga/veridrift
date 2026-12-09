"""Run stage: compute and persist committed forecasts for every eligible company (no cherry-picking)."""
from __future__ import annotations

import math

from sqlalchemy import select

from app.models import Company, Forecast
from services.forecast import MODEL_VERSION, feature_snapshot, run_forecast


def target_text(horizon: int, bench: dict) -> str:
    b = bench.get("code", "benchmark") + (" (internal proxy, not official)" if bench.get("is_proxy") else "")
    return f"P(company {horizon}-session price return > {b} {horizon}-session return); ties count as not outperforming"


def evidence_ids_for(panel, code: str, as_of: str, bundle: dict | None) -> list[str]:
    ids: list[str] = []
    for f, s in (panel.fund.get(code) or {}).items():
        dates, cids = s.attrs.get("dates", []), s.attrs.get("ids", [])
        if f.startswith("fund_"):
            prior = [cid for d, cid in zip(dates, cids, strict=False) if d <= as_of]
            if prior:
                ids.append(prior[-1])
        else:
            lo = panel.sessions[max(0, len(panel.sessions) - 31)]
            ids += [cid for d, cid in zip(dates, cids, strict=False) if lo < d <= as_of]
    if bundle:
        ids += [c["id"] for c in bundle["claims"] if c["metric"].startswith("quant:")]
    return sorted(dict.fromkeys(ids))


def stage_forecast(db, run, ctx, progress):
    ds = ctx["dataset"]
    horizon = int(run.config.get("horizon", 20))
    res = run_forecast(db, ds, run.as_of, horizon)
    progress(0.8)
    comps = {c.code: c for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    ctx["forecast"] = res
    committed = excluded = 0
    if not res.get("available"):
        for code in run.companies:
            db.add(Forecast(id=f"fc-{run.id}-{code}"[:80], run_id=run.id, company_id=comps[code].id, as_of=run.as_of, target=target_text(horizon, {}),
                            horizon=horizon, status="excluded", benchmark_code="n/a", model_version=MODEL_VERSION,
                            exclusion_reason=f"model unavailable: {res.get('reason')}"))
        ctx["summary"]["forecast"] = {"available": False, "reason": res.get("reason")}
        db.commit()
        return
    panel, preds, unc, X = res["panel"], res["preds"], res["uncertainty"], res["latest_X"]
    bench = panel.bench
    for code in run.companies:
        row = X.loc[code] if code in X.index else None
        reason = None
        if row is None:
            reason = "no price at as-of session"
        elif row[["mom_20", "vol_20"]].isna().any():
            reason = "insufficient price history for features (need >= 60 sessions)"
        base = dict(id=f"fc-{run.id}-{code}"[:80], run_id=run.id, company_id=comps[code].id, as_of=run.as_of, target=target_text(horizon, bench),
                    horizon=horizon, benchmark_code=bench.get("code", "PROXY-EQW"), model_version=MODEL_VERSION)
        if reason:
            db.add(Forecast(**base, status="excluded", exclusion_reason=reason))
            excluded += 1
            continue
        p = float(preds.loc[code, "p"])
        u = unc.loc[code]
        db.add(Forecast(**base, status="committed", probability=round(p, 6), probability_model_raw=round(float(preds.loc[code, "p_raw"]), 6),
                        uncertainty=None if math.isnan(u["std"]) else round(float(u["std"]), 6),
                        ci_low=None if math.isnan(u["p05"]) else round(float(u["p05"]), 6), ci_high=None if math.isnan(u["p95"]) else round(float(u["p95"]), 6),
                        uncertainty_method=f"date-block bootstrap (B={int(u['draws'])})", direction="outperform" if p >= 0.5 else "underperform",
                        features=feature_snapshot(row), evidence_ids=evidence_ids_for(panel, code, run.as_of, None),
                        scenario_note={}))
        committed += 1
    db.commit()
    m = res["evaluation"].metrics
    ctx["summary"]["forecast"] = {"committed": committed, "excluded": excluded, "evaluation_id": res["evaluation"].id, "selected_model": m["selected_model"],
                                  "brier": m["brier"], "baseline_brier": m["baseline_brier"], "brier_skill": m["brier_skill"],
                                  "skill_significant": m["skill_significant"], "benchmark": bench}
    progress(1.0)


def stage_link_evidence(db, run, ctx, progress):
    """After bundles exist: attach quant claim ids (exact price rows) to each committed forecast."""
    res = ctx.get("forecast") or {}
    if not res.get("available"):
        return
    codes = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == run.dataset_id))}
    for f in db.scalars(select(Forecast).where(Forecast.run_id == run.id, Forecast.status == "committed")):
        code = codes[f.company_id]
        f.evidence_ids = evidence_ids_for(res["panel"], code, run.as_of, ctx["bundles"].get(code))
    db.commit()
