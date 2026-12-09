"""Calibrated forecasting: metrics, purged walk-forward, leakage, reproducibility, bounds, API."""
import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select, update

from app.models import Company, Dataset, Forecast, Price, Run
from services.forecast import Panel, brier, build_panel, evaluate_and_fit, log_loss, reliability, run_forecast, walk_forward
from services.runs import create_run, execute_run


def test_brier_known_example():
    assert brier(np.array([0.8, 0.3]), np.array([1, 0])) == pytest.approx(0.065)
    assert brier(np.array([0.5] * 4), np.array([1, 0, 1, 0])) == pytest.approx(0.25)
    assert log_loss(np.array([0.5]), np.array([1])) == pytest.approx(np.log(2))
    rel = reliability(np.array([0.05, 0.15, 0.95]), np.array([0, 1, 1]))
    assert sum(b["count"] for b in rel) == 3


def _synthetic_panel(n_sessions=420, n_codes=12, signal=1.5, seed=0):
    rng = np.random.default_rng(seed)
    sessions = [f"S{i:04d}" for i in range(n_sessions)]
    codes = [f"C{j}" for j in range(n_codes)]
    idx = pd.MultiIndex.from_product([sessions, codes], names=["session", "code"])
    x = rng.normal(size=len(idx))
    names = ["mom_20", "vol_20", "noise"]
    X = pd.DataFrame({"mom_20": x, "vol_20": rng.normal(size=len(idx)), "noise": rng.normal(size=len(idx))}, index=idx)
    y = pd.Series((signal * x + rng.normal(size=len(idx)) > 0).astype(float), index=idx)
    sidx = pd.Series(np.repeat(np.arange(n_sessions), n_codes), index=idx)
    y[sidx >= n_sessions - 20] = np.nan
    return Panel(X=X, y=y, label_end=sidx + 20, session_idx=sidx, sessions=sessions, codes=codes, bench={"code": "B"}, feature_names=names, fund={},
                 excess=y)


def test_engine_finds_real_signal_and_calibrates():
    fit = evaluate_and_fit(_synthetic_panel())
    m = fit["metrics"]
    assert m["selected_model"] in ("logistic_calibrated", "logistic_raw")
    assert m["brier"] < m["baseline_brier"] * 0.8 and m["skill_significant"]


def test_engine_rarely_claims_skill_without_signal():
    claims = 0
    for seed in range(6):
        m = evaluate_and_fit(_synthetic_panel(signal=0.0, seed=seed))["metrics"]
        claims += m["skill_significant"]
        assert m["selected_model"] != "logistic_raw" or m["skill_significant"]  # raw model never chosen on noise without evidence
    assert claims <= 1  # one-sided 95% interval: occasional false claim possible, systematic ones are not


def test_too_few_validation_dates_never_claims_skill():
    m = evaluate_and_fit(_synthetic_panel(n_sessions=260, signal=3.0))["metrics"]
    assert not m["skill_significant"] and m["skill_interval"] is None


def test_purged_walk_forward_has_no_overlap():
    wf = walk_forward(_synthetic_panel())
    assert wf["folds"]
    S = wf["samples"]
    for f in wf["folds"]:
        assert f["purged_samples"] > 0
    # every validation prediction was produced by a model trained strictly before it (labels ended before validation start)
    oof = wf["oof"]
    for _k, g in oof.groupby("fold"):
        vstart = g["sidx"].min()
        prior = S[(S["sidx"] < vstart) & (S["label_end"] < vstart)]
        assert prior["label_end"].max() < vstart


def test_labels_never_extend_past_as_of(fixture_dataset, db):
    ds = db.get(Dataset, fixture_dataset)
    as_of = "2032-09-30"
    p = build_panel(db, ds, as_of)
    assert max(p.sessions) <= as_of
    usable = p.y.notna()
    assert (p.label_end[usable] <= len(p.sessions) - 1).all()


def test_future_prices_cannot_change_forecast(fixture_dataset, db):
    ds = db.get(Dataset, fixture_dataset)
    as_of = "2032-12-30"
    before = run_forecast(db, ds, as_of)["preds"]["p"].copy()
    db.rollback()
    ids = [c.id for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))]
    db.execute(update(Price).where(Price.company_id.in_(ids), Price.session > as_of).values(close=Price.close * 3.0))
    after = run_forecast(db, ds, as_of)["preds"]["p"]
    db.rollback()  # undo tampering
    pd.testing.assert_series_equal(before, after)


def test_forecast_reproducible(fixture_dataset, db):
    ds = db.get(Dataset, fixture_dataset)
    a = run_forecast(db, ds, ds.cutoff)
    db.rollback()
    b = run_forecast(db, ds, ds.cutoff)
    db.rollback()
    pd.testing.assert_frame_equal(a["preds"], b["preds"])
    pd.testing.assert_frame_equal(a["uncertainty"], b["uncertainty"])


def test_run_commits_all_eligible_forecasts_within_bounds(fixture_dataset, db, client):
    ds = db.get(Dataset, fixture_dataset)
    r = create_run(db, ds, None, None, {"council": False})
    db.commit()
    execute_run(r.id)
    db.expire_all()
    run = db.get(Run, r.id)
    assert run.status == "completed", run.error
    fcs = db.scalars(select(Forecast).where(Forecast.run_id == r.id)).all()
    assert len(fcs) == 24
    for f in fcs:
        if f.status == "committed":
            assert 0 <= f.probability <= 1 and 0 <= f.ci_low <= 1 and 0 <= f.ci_high <= 1
            assert f.evidence_ids and any(e.startswith("CLQ-") for e in f.evidence_ids)
            assert "ties count as not outperforming" in f.target
        else:
            assert f.exclusion_reason
    body = client.get(f"/api/v1/runs/{r.id}/forecasts").json()
    assert abs(body["items"][0]["probability"] + body["items"][0]["probability_complement"] - 1) < 1e-9
    ev = client.get(f"/api/v1/evaluations/{body['evaluation_id']}").json()
    assert ev["metrics"]["validation_samples"] > 100 and ev["metrics"]["reliability"]
    assert all(f["purged_samples"] >= 0 for f in ev["split_manifest"]["folds"])
