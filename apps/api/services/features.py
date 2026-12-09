"""Lagged, as-of price features (vectorised over the whole panel; row t uses data <= t only)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.models import Dataset
from services.asof import price_panel

PRICE_FEATURES = ["mom_5", "mom_20", "mom_60", "rel_20", "rel_60", "vol_20", "dd_60", "vol_anom"]


def load_panels(db: Session, ds: Dataset, as_of: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, dict]:
    """Returns (equity closes, equity volumes, benchmark close series, benchmark info). Columns = codes, index = sessions."""
    close = price_panel(db, ds, as_of, "close")
    volume = price_panel(db, ds, as_of, "volume")
    bench = ds.manifest.get("benchmark", {}) or {}
    indices = set(ds.manifest.get("companies", {}).get("indices", []))
    eq_cols = [c for c in close.columns if c not in indices]
    if bench.get("code") in close.columns and not bench.get("is_proxy"):
        b = close[bench["code"]].astype(float)
    else:
        rets = close[eq_cols].pct_change(fill_method=None)
        b = (1 + rets.mean(axis=1, skipna=True).fillna(0)).cumprod() * 100.0
        bench = {**bench, "code": bench.get("code", "PROXY-EQW"), "is_proxy": True}
    return close[eq_cols].astype(float), volume.reindex(columns=eq_cols).astype(float), b, bench


def feature_panel(close: pd.DataFrame, volume: pd.DataFrame, bench: pd.Series) -> dict[str, pd.DataFrame]:
    rets = close.pct_change(fill_method=None)
    bret = bench.pct_change(fill_method=None)
    f: dict[str, pd.DataFrame] = {}
    for n in (5, 20, 60):
        f[f"mom_{n}"] = close / close.shift(n) - 1
    bm20 = bench / bench.shift(20) - 1
    bm60 = bench / bench.shift(60) - 1
    f["rel_20"] = f["mom_20"].sub(bm20, axis=0)
    f["rel_60"] = f["mom_60"].sub(bm60, axis=0)
    f["vol_20"] = rets.rolling(20, min_periods=15).std()
    f["dd_60"] = close / close.rolling(60, min_periods=20).max() - 1
    v = volume.where(volume > 0)
    f["vol_anom"] = np.log(v.rolling(5, min_periods=3).mean() / v.rolling(60, min_periods=20).mean())
    f["_ret"] = rets
    f["_bench_ret"] = pd.DataFrame({c: bret for c in close.columns})
    return f


def latest_features(close: pd.DataFrame, volume: pd.DataFrame, bench: pd.Series) -> pd.DataFrame:
    fp = feature_panel(close, volume, bench)
    rows = {k: fp[k].iloc[-1] for k in PRICE_FEATURES}
    return pd.DataFrame(rows)


FEATURE_LABEL = {
    "mom_5": "5-session price change", "mom_20": "20-session price change", "mom_60": "60-session price change",
    "rel_20": "20-session return relative to benchmark", "rel_60": "60-session return relative to benchmark",
    "vol_20": "20-session daily return volatility", "dd_60": "drawdown from 60-session high", "vol_anom": "5- vs 60-session volume ratio (log)",
}
