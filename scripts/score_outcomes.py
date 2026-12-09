"""SEPARATE SCORING MODE — evaluator-only.

Scores forecasts that were ALREADY committed by a run against sealed post-cutoff outcomes.  The research pipeline
never imports this file and never reads the sealed folder; this script only runs after forecasts exist and writes a
report.  For the synthetic fixture, the sealed file is fictional data generated alongside the fixture.

    python scripts/score_outcomes.py --run <run_id> [--outcomes data/fixtures/synthetic_v1/sealed_evaluator_only/outcomes_prices.csv]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from sqlalchemy import select  # noqa: E402

from app.db import session_scope  # noqa: E402
from app.models import Company, Dataset, Forecast, Price, Run  # noqa: E402
from services.forecast import brier, log_loss, reliability  # noqa: E402


def score(run_id: str, outcomes_path: Path) -> dict:
    with session_scope() as db:
        run = db.get(Run, run_id)
        if not run or run.status != "completed":
            raise SystemExit(f"run {run_id} not found or not completed")
        ds = db.get(Dataset, run.dataset_id)
        comps = {c.id: c for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
        fcs = db.scalars(select(Forecast).where(Forecast.run_id == run_id)).all()
        bench_code = next((f.benchmark_code for f in fcs if f.status == "committed"), None)
        last_close = {}
        for f in fcs:
            code = comps[f.company_id].code
            p = db.scalars(select(Price).where(Price.company_id == f.company_id, Price.session <= run.as_of).order_by(Price.session.desc()).limit(1)).first()
            last_close[code] = p.close if p else None
        bench_comp = next((c for c in comps.values() if c.code == bench_code), None)
        if bench_comp:
            bp = db.scalars(select(Price).where(Price.company_id == bench_comp.id, Price.session <= run.as_of).order_by(Price.session.desc()).limit(1)).first()
            last_close[bench_code] = bp.close if bp else None
        from app.models import Commitment
        from services.ledger import verify_db

        com = db.scalars(select(Commitment).where(Commitment.ref_id == run_id)).first()
        committed = {}
        if com:
            committed = {f["company_code"]: f["probability"] for f in json.loads(com.payload).get("forecasts", [])}
        rows = [(comps[f.company_id].code, f.status, f.probability, f.horizon, committed.get(comps[f.company_id].code), f.exclusion_reason) for f in fcs]
        chain = verify_db(db)
        meta = {"run_id": run_id, "as_of": run.as_of, "dataset_id": ds.id, "dataset_kind": ds.namespace, "benchmark": bench_code,
                "commitment": {"seq": com.id, "hash": com.hash, "created_at": com.created_at} if com else None, "ledger_valid": chain["valid"]}
    out = pd.read_csv(outcomes_path)
    out = out[out["date"] > meta["as_of"]].sort_values("date")
    sessions = sorted(out["date"].unique())
    results, skipped = [], []
    for code, status, prob, horizon, committed_prob, reason in rows:
        if committed_prob is not None and committed_prob != prob:
            skipped.append({"company": code, "reason": "stored probability differs from ledger commitment (tampering?)"})
            continue
        if status != "committed":
            skipped.append({"company": code, "reason": reason or status})
            continue
        if len(sessions) < horizon:
            skipped.append({"company": code, "reason": f"sealed file has only {len(sessions)} sessions < horizon {horizon}"})
            continue
        end = sessions[horizon - 1]
        c_end = out[(out["company_code"] == code) & (out["date"] == end)]["close"]
        b_end = out[(out["company_code"] == bench_code) & (out["date"] == end)]["close"]
        if c_end.empty or b_end.empty or not last_close.get(code) or not last_close.get(bench_code):
            skipped.append({"company": code, "reason": "missing outcome price"})
            continue
        r_c = float(c_end.iloc[0]) / last_close[code] - 1
        r_b = float(b_end.iloc[0]) / last_close[bench_code] - 1
        results.append({"company": code, "probability": prob, "company_return": round(r_c, 6), "benchmark_return": round(r_b, 6),
                        "outcome": int(r_c > r_b), "horizon_end": end})
    if not results:
        return {**meta, "scored": 0, "skipped": skipped}
    p = np.array([r["probability"] for r in results])
    y = np.array([r["outcome"] for r in results])
    return {**meta, "label": "SYNTHETIC FIXTURE SCORING — not official market analysis" if meta["dataset_kind"] != "official" else "official sealed scoring",
            "scored": len(results), "skipped": skipped, "brier": round(brier(p, y), 5), "brier_coin_flip_0.5": round(brier(np.full(len(y), 0.5), y), 5),
            "log_loss": round(log_loss(p, y), 5), "outperform_rate": round(float(y.mean()), 4), "reliability": reliability(p, y, bins=5),
            "note": f"{len(results)} forecasts is a small sample; Brier differences of this size are not statistically meaningful.", "results": results}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--outcomes", default=str(ROOT / "data/fixtures/synthetic_v1/sealed_evaluator_only/outcomes_prices.csv"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    rep = score(a.run, Path(a.outcomes))
    dest = Path(a.out) if a.out else ROOT / "outputs" / f"sealed_scoring_{a.run}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k not in ("results", "reliability")}, indent=2))
    print("written", dest)


if __name__ == "__main__":
    main()
