"""Portfolio Risk Governor — PAPER ONLY. No orders, no brokerage, no real money, no promised returns.

Long-only, cash allowed, no leverage/shorting.  Constraints (configurable): max position, max sector, minimum cash,
drawdown alert.  Expected relative return is NOT the probability: it is estimated from historical conditional outcomes
(out-of-fold probability bucket -> realised excess return), shrunk toward zero and penalised by forecast uncertainty.
Covariance: Ledoit-Wolf shrinkage of daily returns.  Optimiser: SciPy SLSQP with an independent validator; if it fails,
a deterministic constrained greedy allocator; if nothing is feasible, hold cash and explain.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.covariance import LedoitWolf

PORTFOLIO_METHOD_VERSION = "rg-1.0"
UNKNOWN = "UNKNOWN"
TRADING_DAYS = 252
DEFAULT_CONSTRAINTS = {
    "max_position": 0.10, "max_sector": 0.25, "unknown_sector_max": 0.10, "min_cash": 0.10, "drawdown_alert": 0.15,
    "drawdown_derisk_gross": 0.50, "drawdown_recover": 0.075, "transaction_cost_bps": 15.0, "risk_aversion": 4.0,
    "uncertainty_penalty": 1.0, "turnover_penalty": 1.0, "cov_lookback": 250, "risk_free_rate_annual": 0.0,
}
TOL = 1e-6


def merged_constraints(overrides: dict | None) -> dict:
    c = dict(DEFAULT_CONSTRAINTS)
    for k, v in (overrides or {}).items():
        if k in c and isinstance(v, (int, float)) and math.isfinite(v):
            c[k] = float(v)
    for k in ("max_position", "max_sector", "unknown_sector_max", "min_cash", "drawdown_alert", "drawdown_derisk_gross", "drawdown_recover"):
        c[k] = min(1.0, max(0.0, c[k]))
    c["cov_lookback"] = int(max(60, c["cov_lookback"]))
    return c


# ------------------------------------------------------------------ expected excess return proxy
@dataclass
class ReturnMap:
    centers: np.ndarray
    means: np.ndarray
    counts: np.ndarray
    shrink: float
    method: str

    def __call__(self, p: np.ndarray) -> np.ndarray:
        if len(self.centers) < 2:
            return np.zeros_like(np.asarray(p, float))
        return np.interp(p, self.centers, self.means)

    def as_dict(self) -> dict:
        return {"method": self.method, "bucket_mean_probability": [round(float(x), 4) for x in self.centers],
                "bucket_mean_excess_return_shrunk": [round(float(x), 6) for x in self.means], "bucket_counts": [int(x) for x in self.counts],
                "shrinkage_k": self.shrink}


def fit_return_map(p_hist: np.ndarray, excess_hist: np.ndarray, buckets: int = 5, k: float = 400.0) -> ReturnMap:
    """Historical conditional outcomes: realised excess return by probability quantile bucket, shrunk toward 0 by n/(n+k)."""
    p_hist, excess_hist = np.asarray(p_hist, float), np.asarray(excess_hist, float)
    m = np.isfinite(p_hist) & np.isfinite(excess_hist)
    p_hist, excess_hist = p_hist[m], excess_hist[m]
    if len(p_hist) < 100 or np.ptp(p_hist) < 1e-9:
        return ReturnMap(np.array([]), np.array([]), np.array([]), k, "insufficient history -> zero expected excess")
    qs = np.unique(np.quantile(p_hist, np.linspace(0, 1, buckets + 1)))
    idx = np.clip(np.searchsorted(qs, p_hist, side="right") - 1, 0, len(qs) - 2)
    centers, means, counts = [], [], []
    for b in range(len(qs) - 1):
        sel = idx == b
        n = int(sel.sum())
        if n == 0:
            continue
        centers.append(p_hist[sel].mean())
        means.append(excess_hist[sel].mean() * n / (n + k))
        counts.append(n)
    return ReturnMap(np.array(centers), np.array(means), np.array(counts), k, "probability-bucket conditional excess return, shrunk")


def shrink_cov(returns: pd.DataFrame) -> np.ndarray:
    r = returns.dropna(how="all").fillna(0.0)
    if len(r) < 30:
        v = np.nanvar(returns.values, axis=0)
        return np.diag(np.where(np.isfinite(v) & (v > 0), v, 4e-4))
    return LedoitWolf().fit(r.values).covariance_


# ------------------------------------------------------------------ optimisation
def sector_groups(sectors: list[str]) -> dict[str, list[int]]:
    g: dict[str, list[int]] = {}
    for i, s in enumerate(sectors):
        g.setdefault(s or UNKNOWN, []).append(i)
    return g


def caps_for(sectors: list[str], c: dict) -> dict[str, float]:
    return {s: (c["unknown_sector_max"] if s == UNKNOWN else c["max_sector"]) for s in sector_groups(sectors)}


def validate_weights(w: np.ndarray, sectors: list[str], c: dict, gross_cap: float | None = None) -> dict:
    """Independent check of every invariant. Returns {name: {ok, value, limit}}."""
    w = np.asarray(w, float)
    cash = 1.0 - w.sum()
    gcap = (1 - c["min_cash"]) if gross_cap is None else min(1 - c["min_cash"], gross_cap)
    checks = {
        "no_negative_positions": {"ok": bool((w >= -TOL).all()), "value": float(w.min()) if len(w) else 0.0, "limit": 0.0},
        "max_position": {"ok": bool((w <= c["max_position"] + TOL).all()), "value": float(w.max()) if len(w) else 0.0, "limit": c["max_position"]},
        "min_cash": {"ok": bool(cash >= c["min_cash"] - TOL), "value": float(cash), "limit": c["min_cash"]},
        "gross_exposure": {"ok": bool(w.sum() <= gcap + TOL), "value": float(w.sum()), "limit": gcap},
        "weights_plus_cash_equal_one": {"ok": bool(abs(w.sum() + cash - 1) < 1e-9), "value": float(w.sum() + cash), "limit": 1.0},
        "no_leverage": {"ok": bool(w.sum() <= 1 + TOL), "value": float(w.sum()), "limit": 1.0},
    }
    caps = caps_for(sectors, c)
    worst = {"ok": True, "value": 0.0, "limit": c["max_sector"], "by_sector": {}}
    for s, ids in sector_groups(sectors).items():
        tot = float(w[ids].sum())
        worst["by_sector"][s] = {"weight": round(tot, 6), "cap": caps[s], "ok": tot <= caps[s] + TOL}
        worst["ok"] &= tot <= caps[s] + TOL
        worst["value"] = max(worst["value"], tot)
    checks["max_sector"] = worst
    checks["all_ok"] = all(v["ok"] for k, v in checks.items() if isinstance(v, dict) and "ok" in v)
    return checks


def _objective_terms(c: dict, horizon: int):
    lam, tc = c["risk_aversion"], c["transaction_cost_bps"] / 1e4

    def f(w, mu, cov_h, w_prev):
        return -(w @ mu) + 0.5 * lam * (w @ cov_h @ w) + c["turnover_penalty"] * tc * np.abs(w - w_prev).sum()
    return f


def greedy(mu: np.ndarray, sectors: list[str], c: dict, gross_cap: float) -> np.ndarray:
    """Deterministic fallback: fill highest positive score first, respecting position, sector and gross caps."""
    w = np.zeros(len(mu))
    caps = caps_for(sectors, c)
    used = {s: 0.0 for s in caps}
    budget = gross_cap
    for i in sorted(range(len(mu)), key=lambda i: (-mu[i], i)):
        if mu[i] <= 0 or budget <= TOL:
            break
        s = sectors[i] or UNKNOWN
        x = min(c["max_position"], caps[s] - used[s], budget)
        if x > TOL:
            w[i] = x
            used[s] += x
            budget -= x
    return w


def optimise(mu: np.ndarray, cov_daily: np.ndarray, sectors: list[str], c: dict, horizon: int, w_prev: np.ndarray | None = None,
             gross_cap: float | None = None) -> tuple[np.ndarray, str, list[str]]:
    n = len(mu)
    notes: list[str] = []
    gcap = (1 - c["min_cash"]) if gross_cap is None else min(1 - c["min_cash"], gross_cap)
    if n == 0 or gcap <= TOL:
        return np.zeros(n), "cash", ["no eligible holdings or zero exposure budget: holding cash"]
    w_prev = np.zeros(n) if w_prev is None else w_prev
    cov_h = cov_daily * horizon
    f = _objective_terms(c, horizon)
    cons = [{"type": "ineq", "fun": lambda w: gcap - w.sum()}]
    for s, ids in sector_groups(sectors).items():
        cap = caps_for(sectors, c)[s]
        cons.append({"type": "ineq", "fun": lambda w, ids=ids, cap=cap: cap - w[ids].sum()})
    x0 = np.minimum(np.full(n, gcap / max(n, 1)), c["max_position"]) * 0.5
    method = "slsqp"
    try:
        res = minimize(f, x0, args=(mu, cov_h, w_prev), method="SLSQP", bounds=[(0, c["max_position"])] * n, constraints=cons,
                       options={"maxiter": 300, "ftol": 1e-10})
        w = np.clip(res.x, 0, None)
        w[w < 5e-4] = 0.0  # drop dust positions (< 0.05%)
        ok = res.success and validate_weights(w, sectors, c, gross_cap)["all_ok"]
        if not ok:
            notes.append(f"SLSQP result rejected by validator ({res.message}); using greedy fallback")
    except Exception as e:  # pragma: no cover
        ok = False
        notes.append(f"SLSQP error {type(e).__name__}; using greedy fallback")
    if not ok:
        method = "greedy"
        w = greedy(mu, sectors, c, gcap)
        if not validate_weights(w, sectors, c, gross_cap)["all_ok"]:
            return np.zeros(n), "cash", notes + ["no feasible allocation: holding cash"]
    if w.sum() <= TOL:
        notes.append("no holding has positive risk-adjusted expected excess return: holding cash")
        return np.zeros(n), "cash", notes
    return w, method, notes


def risk_contributions(w: np.ndarray, cov: np.ndarray) -> np.ndarray:
    var = float(w @ cov @ w)
    if var <= 0:
        return np.zeros(len(w))
    return w * (cov @ w) / var


# ------------------------------------------------------------------ metrics
def sharpe(daily: np.ndarray, rf_annual: float = 0.0) -> float | None:
    d = np.asarray(daily, float) - rf_annual / TRADING_DAYS
    sd = d.std(ddof=1) if len(d) > 1 else 0.0
    if not np.isfinite(sd) or sd < 1e-12:
        return None  # zero variance -> N/A
    return float(d.mean() / sd * math.sqrt(TRADING_DAYS))


def max_drawdown(equity: np.ndarray) -> float:
    e = np.asarray(equity, float)
    if len(e) == 0:
        return 0.0
    peak = np.maximum.accumulate(e)
    return float(np.max(1 - e / peak))


# ------------------------------------------------------------------ historical simulation
def backtest(close: pd.DataFrame, bench: pd.Series, oof: pd.DataFrame, prob_col: str, sessions: list[str], sectors: dict[str, str], c: dict,
             horizon: int) -> dict:
    """Walk-forward paper simulation.
    Signals at session t are the out-of-fold probabilities produced by models trained only on labels ending before t.
    Return map and covariance at t use only data available at t.  Trades execute at the close of session t+1
    (next available price), transaction costs charged on turnover; drift between rebalances.
    """
    rets = close.pct_change(fill_method=None).fillna(0.0)
    bret = bench.pct_change(fill_method=None).fillna(0.0)
    codes = list(close.columns)
    secs = [sectors.get(k) or UNKNOWN for k in codes]
    sig_dates = sorted(oof["sidx"].unique())
    reb = sig_dates[::max(1, horizon // 5)] if horizon >= 5 else sig_dates
    if not reb:
        return {"available": False, "reason": "no out-of-fold signals"}
    tc = c["transaction_cost_bps"] / 1e4
    start = int(reb[0]) + 1
    w = np.zeros(len(codes))
    equity, bench_eq, dates, cash_hist, gross_hist = [1.0], [1.0], [sessions[start]], [], []
    turnover_total, alerts, derisk = 0.0, [], False
    peak = 1.0
    pending: dict[int, np.ndarray] = {}
    reb_set = {int(d) for d in reb}
    for t in range(int(reb[0]), len(sessions) - 1):
        if t in reb_set:
            today = oof[oof["sidx"] == t]
            # every earlier signal whose outcome window had fully ended by t (observable, no lookahead)
            past = oof[oof["sidx"] + horizon <= t]
            rmap = fit_return_map(past[prob_col].values, past["excess"].values)
            p = today.set_index("code")[prob_col].reindex(codes)
            mu = np.nan_to_num(rmap(p.values), nan=0.0)
            lo = max(0, t - c["cov_lookback"])
            cov = shrink_cov(rets.iloc[lo + 1:t + 1])
            dd = 1 - equity[-1] / peak
            if dd >= c["drawdown_alert"] and not derisk:
                derisk = True
                alerts.append({"session": sessions[t], "drawdown": round(dd, 4), "action": f"gross exposure capped at {c['drawdown_derisk_gross']:.0%}"})
            elif derisk and dd <= c["drawdown_recover"]:
                derisk = False
                alerts.append({"session": sessions[t], "drawdown": round(dd, 4), "action": "de-risking lifted"})
            gross = c["drawdown_derisk_gross"] if derisk else None
            w_new, _m, _n = optimise(mu, cov, secs, c, horizon, w, gross)
            pending[t + 1] = w_new  # executes at next session close
        # P&L from t to t+1 with current weights (cash earns rf assumption)
        r = rets.iloc[t + 1].values
        cash = 1 - w.sum()
        day = float(w @ r) + cash * c["risk_free_rate_annual"] / TRADING_DAYS
        if t + 1 in pending:
            new = pending.pop(t + 1)
            # drift weights to t+1 close, then trade to target at that close
            grown = w * (1 + r)
            tot = grown.sum() + cash
            drifted = grown / tot if tot > 0 else grown
            to = float(np.abs(new - drifted).sum())
            turnover_total += to
            day -= to * tc
            w = new
        else:
            grown = w * (1 + r)
            tot = grown.sum() + (1 - w.sum())
            w = grown / tot if tot > 0 else grown
        equity.append(equity[-1] * (1 + day))
        bench_eq.append(bench_eq[-1] * (1 + float(bret.iloc[t + 1])))
        dates.append(sessions[t + 1])
        cash_hist.append(1 - w.sum())
        gross_hist.append(w.sum())
        peak = max(peak, equity[-1])
    eq, beq = np.array(equity), np.array(bench_eq)
    daily, bdaily = eq[1:] / eq[:-1] - 1, beq[1:] / beq[:-1] - 1
    years = len(daily) / TRADING_DAYS
    return {
        "available": True, "start": dates[0], "end": dates[-1], "sessions": len(daily), "rebalances": len(reb),
        "execution": "signal at close t, trade at close t+1 (next available price)", "signal_source": f"out-of-fold {prob_col} (walk-forward)",
        "transaction_cost_bps": c["transaction_cost_bps"], "risk_free_assumption_annual": c["risk_free_rate_annual"],
        "portfolio": {"total_return": float(eq[-1] - 1), "annualised_return": float(eq[-1] ** (1 / years) - 1) if years > 0 else None,
                      "annualised_volatility": float(daily.std(ddof=1) * math.sqrt(TRADING_DAYS)) if len(daily) > 1 else None,
                      "sharpe": sharpe(daily, c["risk_free_rate_annual"]), "max_drawdown": max_drawdown(eq),
                      "average_cash": float(np.mean(cash_hist)) if cash_hist else 1.0, "turnover_total": turnover_total},
        "benchmark": {"total_return": float(beq[-1] - 1), "sharpe": sharpe(bdaily, c["risk_free_rate_annual"]), "max_drawdown": max_drawdown(beq),
                      "note": "benchmark held fully invested (no cash), no costs"},
        "drawdown_events": alerts,
        "equity_curve": [{"session": d, "portfolio": round(float(e), 6), "benchmark": round(float(b), 6)} for d, e, b in zip(dates, eq, beq, strict=True)],
        "note": "Historical paper simulation on the dataset only. Not a promise or forecast of future returns.",
    }


# ------------------------------------------------------------------ stress tests
def stress_tests(w: np.ndarray, codes: list[str], secs: list[str], rets: pd.DataFrame, bret: pd.Series, cov_daily: np.ndarray,
                 rate_sensitivity: dict | None = None) -> list[dict]:
    """Explicit-assumption scenarios; estimated losses only, not predictions."""
    r = rets.fillna(0.0).iloc[-250:]
    b = bret.fillna(0.0).iloc[-250:]
    var_b = float(b.var())
    betas = np.array([float(np.cov(r[k], b)[0, 1] / var_b) if var_b > 0 else 1.0 for k in codes])
    out = []
    broad = -0.10
    out.append({"name": "Broad market decline", "assumption": "benchmark -10%; each holding moves by its 250-session beta x benchmark move",
                "estimated_portfolio_return": float(w @ (betas * broad)), "exposure": float(w.sum())})
    sector_w: dict[str, float] = {}
    for i, s in enumerate(secs):
        sector_w[s] = sector_w.get(s, 0.0) + float(w[i])
    top = max(sector_w, key=sector_w.get) if sector_w and max(sector_w.values()) > 0 else None
    if top:
        shock = np.array([-0.20 if s == top else 0.0 for s in secs])
        out.append({"name": f"Sector shock ({top})", "assumption": f"all holdings in largest sector '{top}' fall 20%, others unchanged",
                    "estimated_portfolio_return": float(w @ shock), "exposure": sector_w[top]})
    sd = math.sqrt(max(float(w @ cov_daily @ w), 0.0))
    out.append({"name": "Volatility doubles", "assumption": "covariance x4 (volatility x2); one-day 99% parametric loss (normal)",
                "estimated_portfolio_return": float(-2.326 * 2 * sd), "exposure": float(w.sum())})
    if rate_sensitivity and rate_sensitivity.get("per_100bps"):
        sens = np.array([rate_sensitivity["per_100bps"].get(k, rate_sensitivity.get("default", -0.02)) for k in codes])
        basis = rate_sensitivity["basis"]
    else:
        sens = np.full(len(codes), -0.02)
        basis = "explicit assumption: -2% per +100 bps for every holding (insufficient verified rate events to estimate)"
    out.append({"name": "Rate shock +100 bps", "assumption": basis, "estimated_portfolio_return": float(w @ sens), "exposure": float(w.sum())})
    for o in out:
        o["estimated_portfolio_return"] = round(o["estimated_portfolio_return"], 6)
        o["exposure"] = round(o["exposure"], 6)
        o["label"] = "estimated loss under stated assumption; not an actual or expected future return"
    return out
