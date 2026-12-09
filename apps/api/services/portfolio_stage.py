"""Run stage: build the constrained paper portfolio from COMMITTED forecasts, backtest, stress test, persist."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy import select

from app.models import Claim, Company, Forecast, Holding, Portfolio
from services.features import load_panels
from services.portfolio import (
    PORTFOLIO_METHOD_VERSION,
    UNKNOWN,
    backtest,
    fit_return_map,
    merged_constraints,
    optimise,
    risk_contributions,
    shrink_cov,
    stress_tests,
    validate_weights,
)


def estimate_rate_sensitivity(db, ds, as_of: str, rets: pd.DataFrame, sessions: list[str]) -> dict | None:
    """Return per +100 bps from verified policy-rate-change claims: 5-session return after each event / (bps/100)."""
    eod = f"{as_of}T23:59:59"
    evs = db.scalars(select(Claim).where(Claim.dataset_id == ds.id, Claim.scenario_id.is_(None), Claim.status == "verified",
                                         Claim.metric == "policy_rate_change", Claim.available_at <= eod)).all()
    pts = []
    for e in evs:
        if not e.value:
            continue
        d = e.available_at[:10]
        i = next((k for k, s in enumerate(sessions) if s >= d), None)
        if i is None or i + 5 >= len(sessions):
            continue
        pts.append((e.value / 100.0, (1 + rets.iloc[i + 1:i + 6]).prod() - 1))
    if len(pts) < 3:
        return None
    x = np.array([p[0] for p in pts])
    Y = pd.DataFrame([p[1] for p in pts])
    sens = {c: float(np.dot(x, Y[c].fillna(0)) / np.dot(x, x)) * 0.5 for c in Y.columns}  # through-origin slope, halved (shrinkage)
    return {"per_100bps": sens, "default": -0.02,
            "basis": f"estimated from {len(pts)} verified policy-rate events (5-session reaction, through-origin regression, 50% shrinkage)"}


def build_portfolio(db, run, ctx, w_prev: dict[str, float] | None = None, overrides: dict | None = None, forecasts: dict[str, dict] | None = None) -> Portfolio:
    ds = ctx["dataset"]
    c = merged_constraints({**(run.config.get("constraints") or {}), **(overrides or {})})
    horizon = int(run.config.get("horizon", 20))
    comps = {x.code: x for x in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    if forecasts is None:
        forecasts = {}
        for f in db.scalars(select(Forecast).where(Forecast.run_id == run.id)):
            code = next(k for k, v in comps.items() if v.id == f.company_id)
            forecasts[code] = {"status": f.status, "p": f.probability, "std": f.uncertainty or 0.0, "id": f.id}
    close, _vol, bench, bench_info = load_panels(db, ds, run.as_of)
    rets = close.pct_change(fill_method=None)
    sessions = list(close.index)
    eligible = [k for k in run.companies if forecasts.get(k, {}).get("status") == "committed" and k in close.columns]
    excluded = {k: (forecasts.get(k) or {}).get("status", "no forecast") for k in run.companies if k not in eligible}
    secs = [comps[k].sector or UNKNOWN for k in eligible]
    res = ctx.get("forecast") or {}
    fit = res.get("fit") or {}
    oof = fit.get("oof")
    explanation: dict = {"paper_only": "Paper portfolio for education and evaluation. No orders are placed; no real money; no promised returns."}
    if oof is not None and len(oof):
        panel = res["panel"]
        col = {"logistic_calibrated": "p_cal", "logistic_raw": "p_raw", "base_rate": "p_base"}[fit["selected"]]
        ex = panel.excess.reset_index()
        ex["sidx"] = ex["session"].map({s: i for i, s in enumerate(panel.sessions)})
        oof = oof.merge(ex[["sidx", "code", "excess"]], on=["sidx", "code"], how="left")
        rmap = fit_return_map(oof[col].values, oof["excess"].values)
    else:
        col, rmap = None, fit_return_map(np.array([]), np.array([]))
    p = np.array([forecasts[k]["p"] for k in eligible], float)
    sd = np.array([forecasts[k]["std"] or 0.0 for k in eligible], float)
    mu_raw = rmap(p) if len(p) else np.zeros(0)
    excess_sd = float(np.nanstd(oof["excess"])) if oof is not None and len(oof) else 0.05
    mu = mu_raw - c["uncertainty_penalty"] * sd * excess_sd * 2  # penalise probability uncertainty (mapped to return units)
    cov = shrink_cov(rets[eligible].iloc[-c["cov_lookback"]:]) if eligible else np.zeros((0, 0))
    prev = np.array([(w_prev or {}).get(k, 0.0) for k in eligible])
    w, method, notes = optimise(mu, cov, secs, c, horizon, prev)
    checks = validate_weights(w, secs, c)
    if not checks["all_ok"]:  # pragma: no cover - validator guards the optimiser
        w, method = np.zeros(len(eligible)), "cash"
        notes.append("final validation failed: holding cash")
        checks = validate_weights(w, secs, c)
    rc = risk_contributions(w, cov) if len(w) else np.zeros(0)
    port_var_h = float(w @ cov @ w) * horizon if len(w) else 0.0
    bret = bench.pct_change(fill_method=None)
    stress = stress_tests(w, eligible, secs, rets[eligible], bret, cov, estimate_rate_sensitivity(db, ds, run.as_of, rets[eligible], sessions)) if eligible else []
    bt = None
    if run.config.get("backtest", True) and oof is not None and len(oof) and col:
        sec_map = {k: comps[k].sector or UNKNOWN for k in close.columns}
        bt = backtest(close, bench, oof, col, sessions, sec_map, c, horizon)
    sector_alloc: dict[str, float] = {}
    for s, x in zip(secs, w, strict=True):
        sector_alloc[s] = round(sector_alloc.get(s, 0.0) + float(x), 6)
    turnover = float(np.abs(w - prev).sum()) if len(w) else 0.0
    explanation.update({
        "method": f"{method} on expected excess return proxy minus risk ({c['risk_aversion']}x horizon variance) minus turnover cost",
        "expected_return_proxy": rmap.as_dict(), "uncertainty_penalty": "mu -= penalty x forecast std x 2 x historical excess-return std",
        "covariance": f"Ledoit-Wolf shrinkage on last {c['cov_lookback']} daily returns", "notes": notes, "excluded": excluded,
        "unknown_sector": f"companies without sector metadata share one conservative bucket capped at {c['unknown_sector_max']:.0%}" if UNKNOWN in secs else None,
        "benchmark": bench_info,
    })
    metrics = {"expected_excess_return_horizon": float(w @ mu_raw) if len(w) else 0.0, "volatility_horizon": port_var_h ** 0.5,
               "volatility_annualised": (port_var_h / horizon * 252) ** 0.5, "gross_exposure": float(w.sum()), "holdings": int((w > 0).sum()),
               "turnover_vs_previous": turnover, "estimated_transaction_cost": turnover * c["transaction_cost_bps"] / 1e4,
               "sector_allocation": sector_alloc, "backtest": bt, "stress_tests": stress}
    pid = f"pf-{run.id}"[:80]
    old = db.get(Portfolio, pid)
    if old:
        db.delete(old)
        db.flush()
    pf = Portfolio(id=pid, run_id=run.id, as_of=run.as_of, cash=round(1 - float(w.sum()), 10), constraints=c, metrics=metrics, checks=checks,
                   explanation=explanation, method=f"{PORTFOLIO_METHOD_VERSION}:{method}")
    for k, x, s, m, r in zip(eligible, w, secs, mu_raw, rc, strict=True):
        if x > 0:
            pf.holdings.append(Holding(company_id=comps[k].id, weight=round(float(x), 10), sector=s, expected_excess=float(m), risk_contribution=float(r)))
    db.add(pf)
    db.commit()
    return pf


def stage_portfolio(db, run, ctx, progress):
    if not run.config.get("portfolio", True):
        ctx["summary"]["portfolio"] = {"skipped": True}
        return
    pf = build_portfolio(db, run, ctx)
    bt = pf.metrics.get("backtest") or {}
    ctx["summary"]["portfolio"] = {"id": pf.id, "cash": pf.cash, "holdings": len(pf.holdings), "method": pf.method, "checks_ok": pf.checks.get("all_ok"),
                                   "backtest_sharpe": (bt.get("portfolio") or {}).get("sharpe"), "backtest_max_drawdown": (bt.get("portfolio") or {}).get("max_drawdown")}
    progress(1.0)
