"""Probability Calibration Engine (deterministic statistics; the LLM never sets a probability).

Target   : P( company price return over the next H sessions > benchmark return over the same sessions ), ties = no.
Features : lagged price features (momentum, relative strength, volatility, drawdown, volume anomaly) and verified
           fundamentals/events joined by AVAILABILITY time (merge-as-of), never by period end.
Labels   : a sample at session t is usable only if t+H <= as_of, so training never touches the sealed period.
Validation: expanding-window walk-forward over date blocks (all companies of a date stay together), purging
           training samples whose label window overlaps the validation block.
Models   : empirical base rate vs L2 logistic regression (preprocessing fitted on training folds only).
Calibration: Platt scaling fitted on out-of-fold predictions from EARLIER folds only; with too few samples the
           prediction is shrunk toward the training base rate.  Model choice is by validation Brier.
Uncertainty: date-block bootstrap refits (B draws) -> std and 5-95% band of each probability.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Claim, Company, Dataset, EvaluationRun
from services.asof import LeakageError
from services.features import PRICE_FEATURES, feature_panel, load_panels

MODEL_VERSION = "fc-logit-platt-1.0"
FUND_METRICS = {"revenue_growth_yoy": "fund_rev_growth", "ebitda_margin": "fund_margin", "debt_to_equity": "fund_de"}
EVENT_WINDOW = 30
SAMPLE_STEP = 5
WARMUP = 60
MIN_TRAIN_DATES = 24
VAL_BLOCK_DATES = 12
MIN_PLATT = 150
BOOTSTRAP_B = 30
MIN_SIGNIFICANCE_DATES = 24  # fewer validation dates -> no significance claim


def brier(p: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean((np.asarray(p, float) - np.asarray(y, float)) ** 2))


def log_loss(p: np.ndarray, y: np.ndarray) -> float:
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    y = np.asarray(y, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def reliability(p: np.ndarray, y: np.ndarray, bins: int = 10) -> list[dict]:
    p, y = np.asarray(p, float), np.asarray(y, float)
    out = []
    edges = np.linspace(0, 1, bins + 1)
    for i in range(bins):
        m = (p >= edges[i]) & (p < edges[i + 1] if i < bins - 1 else p <= edges[i + 1])
        if m.sum():
            out.append({"bin": f"{edges[i]:.1f}-{edges[i + 1]:.1f}", "mean_predicted": float(p[m].mean()), "observed_rate": float(y[m].mean()), "count": int(m.sum())})
    return out


def auc(p: np.ndarray, y: np.ndarray) -> float | None:
    y = np.asarray(y, int)
    if y.min() == y.max():
        return None
    from sklearn.metrics import roc_auc_score

    return float(roc_auc_score(y, p))


# ------------------------------------------------------------------ dataset construction
def _fundamental_series(db: Session, ds: Dataset, as_of: str) -> dict[str, dict[str, pd.Series]]:
    """code -> feature -> Series(value, index=availability date) from VERIFIED claims available by as_of."""
    eod = f"{as_of}T23:59:59"
    comps = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    out: dict[str, dict[str, list]] = {}
    q = select(Claim).where(Claim.dataset_id == ds.id, Claim.scenario_id.is_(None), Claim.status == "verified", Claim.company_id.is_not(None),
                            Claim.available_at <= eod, Claim.metric.in_(list(FUND_METRICS) + ["event:%"]) | Claim.metric.like("event:%"))
    for c in db.scalars(q):
        code = comps.get(c.company_id)
        avail = (c.details or {}).get("corroborated_at") or c.available_at
        if not code or not avail or avail > eod:
            continue
        d = avail[:10]
        if c.metric in FUND_METRICS:
            out.setdefault(code, {}).setdefault(FUND_METRICS[c.metric], []).append((d, c.value, c.id))
        elif c.metric.startswith("event:") and not (c.details or {}).get("hedged"):
            key = "evt_pos" if c.polarity == "positive" else "evt_neg" if c.polarity == "negative" else None
            if key:
                out.setdefault(code, {}).setdefault(key, []).append((d, 1.0, c.id))
    series: dict[str, dict[str, pd.Series]] = {}
    for code, feats in out.items():
        for f, rows in feats.items():
            rows.sort()
            s = pd.Series([r[1] for r in rows], index=pd.to_datetime([r[0] for r in rows]))
            s.attrs["ids"] = [r[2] for r in rows]
            s.attrs["dates"] = [r[0] for r in rows]
            series.setdefault(code, {})[f] = s
    return series


@dataclass
class Panel:
    X: pd.DataFrame            # index (session, code)
    y: pd.Series               # labels (NaN where label window not complete by as_of)
    label_end: pd.Series       # session index of label end
    session_idx: pd.Series     # session position
    sessions: list[str]
    codes: list[str]
    bench: dict
    feature_names: list[str]
    fund: dict
    excess: pd.Series


def build_panel(db: Session, ds: Dataset, as_of: str, horizon: int = 20) -> Panel:
    close, volume, bench_series, bench = load_panels(db, ds, as_of)
    if close.index.max() > as_of:
        raise LeakageError("price panel beyond as_of")
    fp = feature_panel(close, volume, bench_series)
    sessions = list(close.index)
    pos = {s: i for i, s in enumerate(sessions)}
    fwd = close.shift(-horizon) / close - 1
    bfwd = bench_series.shift(-horizon) / bench_series - 1
    excess = fwd.sub(bfwd, axis=0)  # NaN for the last `horizon` sessions -> label not yet observable at as_of
    fund = _fundamental_series(db, ds, as_of)
    sdt = pd.to_datetime(pd.Index(sessions))
    frames = []
    for code in close.columns:
        df = pd.DataFrame({k: fp[k][code].values for k in PRICE_FEATURES}, index=sessions)
        for f in ("fund_rev_growth", "fund_margin", "fund_de"):
            s = fund.get(code, {}).get(f)
            if s is not None and len(s):
                # value known at each session = last value whose availability date <= session date
                df[f] = s.groupby(level=0).last().reindex(sdt, method="ffill").values
            else:
                df[f] = np.nan
        for f in ("evt_pos", "evt_neg"):
            s = fund.get(code, {}).get(f)
            cnt = np.zeros(len(sessions))
            if s is not None and len(s):
                ev_dates = s.index.values
                for i, d in enumerate(sdt.values):
                    lo = sdt.values[max(0, i - EVENT_WINDOW)]
                    cnt[i] = ((ev_dates <= d) & (ev_dates > lo)).sum()
            df[f] = cnt
        df["code"] = code
        df["session"] = sessions
        df["excess"] = excess[code].values
        frames.append(df)
    big = pd.concat(frames, ignore_index=True)
    big["sidx"] = big["session"].map(pos)
    big = big.set_index(["session", "code"]).sort_index()
    names = PRICE_FEATURES + ["fund_rev_growth", "fund_margin", "fund_de", "evt_pos", "evt_neg"]
    y = (big["excess"] > 0).astype(float).where(big["excess"].notna())
    return Panel(X=big[names], y=y, label_end=big["sidx"] + horizon, session_idx=big["sidx"], sessions=sessions,
                 codes=list(close.columns), bench=bench, feature_names=names, fund=fund, excess=big["excess"])


C_GRID = (0.003, 0.01, 0.03, 0.1, 0.3)


def _model(C: float = 0.03):
    return make_pipeline(SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True), StandardScaler(),
                         LogisticRegression(C=C, max_iter=500))


def select_C(train: pd.DataFrame, names: list[str]) -> float:
    """Choose L2 strength on an inner, purged, time-ordered split of the TRAINING data only."""
    dates = sorted(train["sidx"].unique())
    if len(dates) < 16:
        return 0.03
    cut = dates[int(len(dates) * 0.7)]
    tr = train[(train["sidx"] < cut) & (train["label_end"] < cut)]
    va = train[train["sidx"] >= cut]
    if tr["y"].nunique() < 2 or va.empty:
        return 0.03
    scores = {C: brier(_model(C).fit(tr[names], tr["y"].astype(int)).predict_proba(va[names])[:, 1], va["y"].values) for C in C_GRID}
    return min(scores, key=scores.get)


def _platt_fit(p_raw: np.ndarray, y: np.ndarray):
    if len(p_raw) < MIN_PLATT or y.min() == y.max():
        return None
    z = np.log(np.clip(p_raw, 1e-4, 1 - 1e-4) / (1 - np.clip(p_raw, 1e-4, 1 - 1e-4))).reshape(-1, 1)
    return LogisticRegression(C=1e6, max_iter=500).fit(z, y.astype(int))


def _platt_apply(cal, p_raw: np.ndarray, base: float, n_train: int) -> np.ndarray:
    if cal is None:
        w = n_train / (n_train + 2000.0)  # shrink toward base rate when calibration data are insufficient
        return w * p_raw + (1 - w) * base
    z = np.log(np.clip(p_raw, 1e-4, 1 - 1e-4) / (1 - np.clip(p_raw, 1e-4, 1 - 1e-4))).reshape(-1, 1)
    return cal.predict_proba(z)[:, 1]


def _samples(panel: Panel, horizon: int, as_of_idx: int) -> pd.DataFrame:
    m = panel.session_idx >= WARMUP
    m &= (panel.session_idx - WARMUP) % SAMPLE_STEP == 0
    m &= panel.label_end <= as_of_idx  # label fully observable at as_of
    m &= panel.y.notna()
    m &= panel.X["mom_20"].notna()
    return pd.DataFrame({"sidx": panel.session_idx[m], "label_end": panel.label_end[m], "y": panel.y[m]}).join(panel.X[m])


def walk_forward(panel: Panel, horizon: int = 20) -> dict:
    as_of_idx = len(panel.sessions) - 1
    S = _samples(panel, horizon, as_of_idx)
    dates = sorted(S["sidx"].unique())
    folds, oof = [], []
    k0 = MIN_TRAIN_DATES
    prev_raw, prev_y = np.array([]), np.array([])
    while k0 < len(dates):
        val_dates = dates[k0: k0 + VAL_BLOCK_DATES]
        vstart = val_dates[0]
        train = S[(S["sidx"] < vstart) & (S["label_end"] < vstart)]  # purge overlapping label windows
        purged = int(((S["sidx"] < vstart) & (S["label_end"] >= vstart)).sum())
        val = S[S["sidx"].isin(val_dates)]
        if train["y"].nunique() < 2 or val.empty:
            k0 += VAL_BLOCK_DATES
            continue
        C = select_C(train, panel.feature_names)
        mdl = _model(C).fit(train[panel.feature_names], train["y"].astype(int))
        raw = mdl.predict_proba(val[panel.feature_names])[:, 1]
        base = float(train["y"].mean())
        cal = _platt_fit(prev_raw, prev_y)  # calibrator uses only EARLIER folds' out-of-fold predictions
        calp = _platt_apply(cal, raw, base, len(prev_raw))
        oof.append(pd.DataFrame({"sidx": val["sidx"].values, "code": val.index.get_level_values("code"), "y": val["y"].values,
                                 "p_base": base, "p_raw": raw, "p_cal": calp, "fold": len(folds)}))
        folds.append({"fold": len(folds), "train_sessions": [panel.sessions[int(train["sidx"].min())], panel.sessions[int(train["sidx"].max())]],
                      "validation_sessions": [panel.sessions[int(val_dates[0])], panel.sessions[int(val_dates[-1])]],
                      "train_samples": int(len(train)), "purged_samples": purged, "validation_samples": int(len(val)),
                      "train_base_rate": round(base, 4), "l2_C": C, "calibration": "platt(earlier folds)" if cal is not None else "shrink-to-base-rate"})
        prev_raw = np.concatenate([prev_raw, raw])
        prev_y = np.concatenate([prev_y, val["y"].values])
        k0 += VAL_BLOCK_DATES
    oof_df = pd.concat(oof, ignore_index=True) if oof else pd.DataFrame(columns=["y", "p_base", "p_raw", "p_cal"])
    return {"samples": S, "oof": oof_df, "folds": folds}


def _metrics(oof_df: pd.DataFrame, col: str) -> dict:
    p, y = oof_df[col].values, oof_df["y"].values
    return {"brier": round(brier(p, y), 5), "log_loss": round(log_loss(p, y), 5), "auc": None if auc(p, y) is None else round(auc(p, y), 4)}


def block_bootstrap_brier(oof_df: pd.DataFrame, col: str, block_dates: int = 4, B: int = 200, seed: int = 7) -> dict:
    """CI for Brier skill vs base rate, resampling blocks of consecutive validation dates."""
    rng = np.random.default_rng(seed)
    dates = sorted(oof_df["sidx"].unique())
    blocks = [dates[i:i + block_dates] for i in range(0, len(dates), block_dates)]
    skills = []
    for _ in range(B):
        pick = [blocks[i] for i in rng.integers(0, len(blocks), len(blocks))]
        idx = np.concatenate([oof_df.index[oof_df["sidx"].isin(b)].values for b in pick])
        o = oof_df.loc[idx]
        bb = brier(o["p_base"], o["y"])
        skills.append(1 - brier(o[col], o["y"]) / bb if bb > 0 else 0.0)
    return {"brier_skill_p05": round(float(np.percentile(skills, 5)), 4), "brier_skill_p95": round(float(np.percentile(skills, 95)), 4), "draws": B}


def evaluate_and_fit(panel: Panel, horizon: int = 20) -> dict:
    wf = walk_forward(panel, horizon)
    oof_df, S = wf["oof"], wf["samples"]
    if oof_df.empty:
        return {"available": False, "reason": "insufficient labelled history for walk-forward validation", **wf}
    m = {"base_rate": _metrics(oof_df, "p_base"), "logistic_raw": _metrics(oof_df, "p_raw"), "logistic_calibrated": _metrics(oof_df, "p_cal")}
    # model choice on validation Brier only (never sealed outcomes)
    cols = {"logistic_calibrated": "p_cal", "logistic_raw": "p_raw", "base_rate": "p_base"}
    n_dates = int(oof_df["sidx"].nunique())
    enough = n_dates >= MIN_SIGNIFICANCE_DATES
    best = min(("logistic_calibrated", "logistic_raw"), key=lambda k: m[k]["brier"])
    best_ci = block_bootstrap_brier(oof_df, cols[best]) if enough else None
    if best_ci and best_ci["brier_skill_p05"] > 0 and m[best]["brier"] < m["base_rate"]["brier"]:
        selected = best  # reliable validation skill
    elif m["logistic_calibrated"]["brier"] <= m["base_rate"]["brier"]:
        selected = "logistic_calibrated"  # conservative: calibrated model shrinks toward the base rate
    else:
        selected = "base_rate"
    sel_col = cols[selected]
    metrics = {
        "target": f"P(company {horizon}-session price return > benchmark {horizon}-session return); ties = not outperform",
        "horizon": horizon, "validation_samples": int(len(oof_df)), "validation_dates": int(oof_df["sidx"].nunique()),
        "positive_rate": round(float(oof_df["y"].mean()), 4), "models": m, "selected_model": selected,
        "brier": m[selected]["brier"], "baseline_brier": m["base_rate"]["brier"],
        "brier_skill": round(1 - m[selected]["brier"] / m["base_rate"]["brier"], 4) if m["base_rate"]["brier"] else None,
        "reliability": reliability(oof_df[sel_col].values, oof_df["y"].values), "reliability_baseline": reliability(oof_df["p_base"].values, oof_df["y"].values),
        "skill_interval": (best_ci if selected == best else block_bootstrap_brier(oof_df, sel_col)) if (enough and selected != "base_rate") else None,
        "significance_min_validation_dates": MIN_SIGNIFICANCE_DATES,
        "validation_periods": [f["validation_sessions"] for f in wf["folds"]],
        "note": "Historical walk-forward validation on data available at the as-of date. Not a guarantee of future accuracy.",
    }
    # final fit on all usable labels; calibrator on all out-of-fold predictions
    final_C = select_C(S, panel.feature_names)
    final = _model(final_C).fit(S[panel.feature_names], S["y"].astype(int))
    cal = _platt_fit(oof_df["p_raw"].values, oof_df["y"].values)
    base = float(S["y"].mean())
    metrics["final_l2_C"] = final_C
    si = metrics.get("skill_interval")
    metrics["skill_significant"] = bool(si and si["brier_skill_p05"] > 0)
    metrics["skill_statement"] = ("Validation skill over the base rate is positive across the bootstrap interval." if metrics["skill_significant"]
                                  else "Too few validation dates to assess skill." if not enough
                                  else "No statistically reliable skill over the historical base rate; probabilities stay close to the base rate.")
    return {"available": True, "metrics": metrics, "folds": wf["folds"], "selected": selected, "model": final, "calibrator": cal, "base": base, "C": final_C,
            "n_train": int(len(S)), "samples": S, "oof": oof_df}


def predict_latest(panel: Panel, fit: dict, X: pd.DataFrame | None = None) -> pd.DataFrame:
    """Predict at the as-of session. X (rows = codes) may be a scenario-modified copy of the latest features."""
    if X is None:
        X = panel.X.xs(panel.sessions[-1], level="session")
    raw = fit["model"].predict_proba(X[panel.feature_names])[:, 1]
    cal = _platt_apply(fit["calibrator"], raw, fit["base"], len(fit["oof"]))
    sel = fit["selected"]
    p = {"logistic_calibrated": cal, "logistic_raw": raw, "base_rate": np.full(len(raw), fit["base"])}[sel]
    return pd.DataFrame({"p": p, "p_raw": raw}, index=X.index)


def bootstrap_uncertainty(panel: Panel, fit: dict, B: int = BOOTSTRAP_B, block: int = 4, seed: int = 11, X: pd.DataFrame | None = None) -> pd.DataFrame:
    """Date-block bootstrap: refit the selected pipeline on resampled blocks of sample dates."""
    S = fit["samples"]
    rng = np.random.default_rng(seed)
    dates = sorted(S["sidx"].unique())
    blocks = [dates[i:i + block] for i in range(0, len(dates), block)]
    X = (panel.X.xs(panel.sessions[-1], level="session") if X is None else X)[panel.feature_names]
    draws = []
    for _ in range(B):
        pick = np.concatenate([blocks[i] for i in rng.integers(0, len(blocks), len(blocks))])
        sub = pd.concat([S[S["sidx"] == d] for d in pick])
        if sub["y"].nunique() < 2:
            continue
        if fit["selected"] == "base_rate":
            draws.append(np.full(len(X), sub["y"].mean()))
            continue
        raw = _model(fit.get("C", 0.03)).fit(sub[panel.feature_names], sub["y"].astype(int)).predict_proba(X)[:, 1]
        draws.append(_platt_apply(fit["calibrator"], raw, float(sub["y"].mean()), len(fit["oof"])) if fit["selected"] == "logistic_calibrated" else raw)
    D = np.vstack(draws) if draws else np.full((1, len(X)), np.nan)
    return pd.DataFrame({"std": D.std(axis=0), "p05": np.percentile(D, 5, axis=0), "p95": np.percentile(D, 95, axis=0), "draws": len(draws)}, index=X.index)


def stable_id(*parts) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:16]


def run_forecast(db: Session, ds: Dataset, as_of: str, horizon: int = 20, codes: list[str] | None = None) -> dict:
    """Full pipeline for one as-of date. Returns predictions + evaluation record (not yet persisted as forecasts)."""
    panel = build_panel(db, ds, as_of, horizon)
    fit = evaluate_and_fit(panel, horizon)
    if not fit.get("available"):
        return {"available": False, "reason": fit.get("reason"), "panel": panel}
    preds = predict_latest(panel, fit)
    unc = bootstrap_uncertainty(panel, fit)
    ev = EvaluationRun(id=f"eval-{uuid.uuid4().hex[:12]}", dataset_id=ds.id, kind="walk_forward", model_version=MODEL_VERSION,
                       split_manifest={"as_of": as_of, "horizon": horizon, "sample_step_sessions": SAMPLE_STEP, "warmup_sessions": WARMUP,
                                       "min_train_dates": MIN_TRAIN_DATES, "validation_block_dates": VAL_BLOCK_DATES,
                                       "purging": "training samples whose label window ends at/after validation start are removed",
                                       "grouping": "all companies of a session date stay in the same split", "folds": fit["folds"],
                                       "features": panel.feature_names, "benchmark": panel.bench},
                       metrics=fit["metrics"])
    db.add(ev)
    db.flush()
    last = panel.sessions[-1]
    latest_X = panel.X.xs(last, level="session")
    return {"available": True, "panel": panel, "fit": fit, "preds": preds, "uncertainty": unc, "evaluation": ev, "latest_X": latest_X,
            "codes": codes or panel.codes}


def feature_snapshot(row: pd.Series) -> dict:
    return {k: (None if (v is None or (isinstance(v, float) and math.isnan(v))) else round(float(v), 6)) for k, v in row.items()}


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
