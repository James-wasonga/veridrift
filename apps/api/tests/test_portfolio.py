"""Risk governor invariants, metrics, fallback, no-lookahead backtest, stress tests, API."""
import math

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select

from app.models import Dataset, Portfolio
from services.portfolio import (
    UNKNOWN,
    backtest,
    fit_return_map,
    greedy,
    max_drawdown,
    merged_constraints,
    optimise,
    sharpe,
    stress_tests,
    validate_weights,
)
from services.runs import create_run, execute_run

C = merged_constraints(None)


def test_sharpe_and_drawdown_known_values():
    d = np.array([0.01, -0.01, 0.02, 0.0])
    assert sharpe(d) == pytest.approx(d.mean() / d.std(ddof=1) * math.sqrt(252))
    assert sharpe(np.zeros(10)) is None  # zero variance -> N/A
    assert max_drawdown(np.array([1.0, 1.2, 0.9, 1.1, 0.6, 1.3])) == pytest.approx(0.5)
    assert max_drawdown(np.array([1.0, 1.1, 1.2])) == 0.0


@pytest.mark.parametrize("seed", range(8))
def test_optimiser_respects_all_caps(seed):
    rng = np.random.default_rng(seed)
    n = 20
    mu = rng.normal(0.01, 0.02, n)
    a = rng.normal(size=(n, n)) * 0.01
    cov = a @ a.T + np.eye(n) * 1e-4
    secs = [["A", "B", "C", UNKNOWN][i % 4] for i in range(n)]
    w, method, _ = optimise(mu, cov, secs, C, 20)
    chk = validate_weights(w, secs, C)
    assert chk["all_ok"], chk
    assert (w >= 0).all() and w.max() <= 0.10 + 1e-6 and 1 - w.sum() >= 0.10 - 1e-6
    assert chk["max_sector"]["by_sector"][UNKNOWN]["weight"] <= C["unknown_sector_max"] + 1e-6


def test_greedy_fallback_respects_caps_and_is_deterministic():
    mu = np.array([0.05, 0.04, 0.03, 0.02, 0.01, -0.01])
    secs = ["A", "A", "A", "B", "B", "B"]
    w1, w2 = greedy(mu, secs, C, 0.9), greedy(mu, secs, C, 0.9)
    assert np.array_equal(w1, w2)
    assert validate_weights(w1, secs, C)["all_ok"]
    assert w1[5] == 0  # negative score never bought
    assert w1[:3].sum() <= 0.25 + 1e-9


def test_validator_catches_violations():
    secs = ["A", "A", "A"]
    assert not validate_weights(np.array([0.2, 0.0, 0.0]), secs, C)["all_ok"]           # position cap
    assert not validate_weights(np.array([0.1, 0.1, 0.1]), secs, C)["all_ok"]           # sector cap
    assert not validate_weights(np.array([-0.01, 0.05, 0.05]), secs, C)["all_ok"]       # short
    assert not validate_weights(np.array([0.1] * 10), [str(i) for i in range(10)], C)["all_ok"]  # cash floor


def test_no_positive_edge_or_zero_budget_holds_cash():
    w, method, notes = optimise(np.array([-0.01, -0.02]), np.eye(2) * 1e-4, ["A", "B"], C, 20)
    assert method == "cash" and w.sum() == 0 and notes
    w, method, notes = optimise(np.array([0.05]), np.eye(1) * 1e-4, ["A"], merged_constraints({"min_cash": 1.0}), 20)
    assert method == "cash" and w.sum() == 0


def test_return_map_is_not_probability():
    rng = np.random.default_rng(0)
    p = rng.uniform(0.3, 0.7, 3000)
    ex = (p - 0.5) * 0.1 + rng.normal(0, 0.05, 3000)
    m = fit_return_map(p, ex)
    assert m(np.array([0.69]))[0] > m(np.array([0.31]))[0]
    assert abs(m(np.array([0.69]))[0]) < 0.05  # a return, shrunk — never the probability itself
    assert fit_return_map(p[:50], ex[:50])(np.array([0.7]))[0] == 0  # insufficient history -> zero


def _toy_market(n=300, k=6, seed=1):
    rng = np.random.default_rng(seed)
    sessions = [f"2030-{i:04d}" for i in range(n)]
    r = rng.normal(0.0003, 0.01, (n, k))
    close = pd.DataFrame(100 * np.cumprod(1 + r, axis=0), index=sessions, columns=[f"C{i}" for i in range(k)])
    bench = close.mean(axis=1)
    rows = []
    for t in range(80, n - 20, 5):
        for c in close.columns:
            rows.append({"sidx": t, "code": c, "p_cal": float(rng.uniform(0.4, 0.6)), "excess": float(rng.normal(0, 0.03))})
    return close, bench, pd.DataFrame(rows), sessions


def test_backtest_has_no_lookahead():
    close, bench, oof, sessions = _toy_market()
    secs = {c: "S" + c[-1] for c in close.columns}
    a = backtest(close, bench, oof, "p_cal", sessions, secs, C, 20)
    cut = 200
    oof2 = oof.copy()
    oof2.loc[oof2["sidx"] > cut, "p_cal"] = 0.99  # change only future signals
    close2 = close.copy()
    close2.iloc[cut + 2:] *= 5  # and future prices
    b = backtest(close2, bench, oof2, "p_cal", sessions, secs, C, 20)
    ea = {e["session"]: e["portfolio"] for e in a["equity_curve"]}
    eb = {e["session"]: e["portfolio"] for e in b["equity_curve"]}
    for s in sessions[81:cut + 1]:
        assert ea[s] == pytest.approx(eb[s]), s
    assert a["portfolio"]["max_drawdown"] >= 0 and a["portfolio"]["average_cash"] >= C["min_cash"] - 1e-9


def test_drawdown_alert_triggers_derisking():
    close, bench, oof, sessions = _toy_market(seed=4)
    close.iloc[150:] *= np.linspace(1, 0.4, len(close) - 150)[:, None]  # deep crash
    oof["p_cal"] = np.random.default_rng(2).uniform(0.55, 0.65, len(oof))
    oof["excess"] = 0.05
    secs = {c: "S" + c[-1] for c in close.columns}
    bt = backtest(close, bench, oof, "p_cal", sessions, secs, merged_constraints({"drawdown_alert": 0.03}), 20)
    assert any("capped" in e["action"] for e in bt["drawdown_events"])


def test_stress_tests_are_labelled_estimates():
    close, bench, _oof, _s = _toy_market()
    rets = close.pct_change()
    w = np.array([0.1, 0.1, 0.1, 0.1, 0.0, 0.0])
    out = stress_tests(w, list(close.columns), ["A", "A", "B", "B", "C", "C"], rets, bench.pct_change(), np.cov(rets.dropna().T.values))
    names = {o["name"].split(" (")[0] for o in out}
    assert {"Broad market decline", "Sector shock", "Volatility doubles", "Rate shock +100 bps"} <= names
    assert all(o["estimated_portfolio_return"] <= 0 and "not an actual" in o["label"] for o in out)


def test_run_portfolio_integration(fixture_dataset, db, client):
    ds = db.get(Dataset, fixture_dataset)
    r = create_run(db, ds, None, None, {"council": False, "constraints": {"max_position": 0.08, "max_sector": 0.2, "min_cash": 0.15}})
    db.commit()
    execute_run(r.id)
    db.expire_all()
    pf = db.scalars(select(Portfolio).where(Portfolio.run_id == r.id)).first()
    assert pf and pf.checks["all_ok"]
    assert all(h.weight <= 0.08 + 1e-9 for h in pf.holdings) and pf.cash >= 0.15 - 1e-9
    assert abs(sum(h.weight for h in pf.holdings) + pf.cash - 1) < 1e-9
    body = client.get(f"/api/v1/runs/{r.id}/portfolio").json()
    assert "Paper portfolio only" in body["disclosure"] and body["constraints"]["max_position"] == 0.08
    bt = body["metrics"]["backtest"]
    assert bt["available"] and bt["equity_curve"] and "Not a promise" in bt["note"]
    assert client.post("/api/v1/runs", json={"config": {"constraints": {"max_position": 2}}}).status_code == 422
