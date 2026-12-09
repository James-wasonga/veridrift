"""Forecast Commitment Ledger: append-only SHA-256 hash chain.

record hash = SHA-256( canonical JSON of {seq, record_type, ref_id, previous_hash, created_at, payload} )
The application exposes no update or delete routes for commitments.  LIMITATION (disclosed in UI/README): a hash chain
stored in the same database proves internal consistency and detects partial edits, but it is not an external timestamp
proof and cannot detect a complete rewrite of the database.  Publishing the head hash externally would close that gap.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Commitment

GENESIS = "0" * 64
LEDGER_VERSION = "ledger-1.0"
_lock = threading.Lock()
LIMITATION = ("Hash chain detects edits to individual records within this database. It is not an external timestamp proof "
              "and does not protect against a complete rewrite of the database; publish the head hash externally for that.")


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def record_hash(seq: int, record_type: str, ref_id: str, previous_hash: str, created_at: str, payload_canonical: str) -> str:
    env = canonical({"seq": seq, "record_type": record_type, "ref_id": ref_id, "previous_hash": previous_hash, "created_at": created_at,
                     "payload_sha256": hashlib.sha256(payload_canonical.encode()).hexdigest(), "version": LEDGER_VERSION})
    return hashlib.sha256(env.encode()).hexdigest()


def append(db: Session, record_type: str, ref_id: str, payload: dict) -> Commitment:
    with _lock:
        head = db.scalars(select(Commitment).order_by(Commitment.id.desc()).limit(1)).first()
        prev = head.hash if head else GENESIS
        seq = (head.id if head else 0) + 1
        created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        pc = canonical(payload)
        c = Commitment(id=seq, record_type=record_type, ref_id=ref_id, previous_hash=prev, created_at=created, payload=pc,
                       hash=record_hash(seq, record_type, ref_id, prev, created, pc))
        db.add(c)
        db.flush()
        return c


def verify(rows: list) -> dict:
    """Verify a chain given rows ordered by id (objects or dicts with the Commitment fields)."""
    prev = GENESIS
    problems = []
    for i, r in enumerate(rows):
        def g(k: str, r=r):
            return r[k] if isinstance(r, dict) else getattr(r, k)

        expected_seq = i + 1
        if g("id") != expected_seq:
            problems.append({"seq": g("id"), "problem": f"sequence gap: expected {expected_seq}"})
        if g("previous_hash") != prev:
            problems.append({"seq": g("id"), "problem": "previous_hash does not match prior record"})
        h = record_hash(g("id"), g("record_type"), g("ref_id"), g("previous_hash"), g("created_at"), g("payload"))
        if h != g("hash"):
            problems.append({"seq": g("id"), "problem": "record hash mismatch (payload or envelope modified)"})
        prev = g("hash")
    return {"valid": not problems, "records": len(rows), "head_hash": prev if rows else GENESIS, "problems": problems[:50], "limitation": LIMITATION}


def verify_db(db: Session) -> dict:
    return verify(db.scalars(select(Commitment).order_by(Commitment.id)).all())


def tamper_demo(db: Session) -> dict:
    """Non-destructive: copy the chain in memory, alter one payload, show verification fails. The database is untouched."""
    rows = [{"id": c.id, "record_type": c.record_type, "ref_id": c.ref_id, "previous_hash": c.previous_hash, "created_at": c.created_at,
             "payload": c.payload, "hash": c.hash} for c in db.scalars(select(Commitment).order_by(Commitment.id))]
    if not rows:
        return {"available": False, "reason": "ledger is empty; complete a run first"}
    original = verify(rows)
    target = rows[len(rows) // 2]
    payload = json.loads(target["payload"])
    mutated = False
    for f in payload.get("forecasts", []):
        if isinstance(f.get("probability"), (int, float)):
            f["probability"] = round(1 - f["probability"], 6)
            mutated = True
            break
    if not mutated:
        payload["tampered"] = True
    target["payload"] = canonical(payload)
    after = verify(rows)
    return {"available": True, "in_memory_only": True, "tampered_record": target["id"],
            "change": "flipped one committed probability p -> 1-p" if mutated else "added a field to the payload",
            "before": {"valid": original["valid"]}, "after": {"valid": after["valid"], "problems": after["problems"][:3]}}


def forecast_set_payload(db: Session, run, ds) -> dict:
    from app.models import Company, Forecast, Portfolio

    codes = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    fcs = sorted(db.scalars(select(Forecast).where(Forecast.run_id == run.id)), key=lambda f: codes[f.company_id])
    pf = db.scalars(select(Portfolio).where(Portfolio.run_id == run.id)).first()
    return {
        "run_id": run.id, "run_kind": run.kind, "scenario_id": run.scenario_id, "parent_run_id": run.parent_run_id,
        "dataset_id": ds.id, "dataset_hash": ds.hash, "dataset_namespace": ds.namespace, "as_of": run.as_of, "config_hash": run.config_hash,
        "model_versions": sorted({f.model_version for f in fcs}),
        "forecasts": [{"forecast_id": f.id, "company_code": codes[f.company_id], "status": f.status, "target": f.target, "horizon": f.horizon,
                       "probability": f.probability, "ci": [f.ci_low, f.ci_high], "evidence_ids": f.evidence_ids, "exclusion_reason": f.exclusion_reason}
                      for f in fcs],
        "portfolio": None if not pf else {"portfolio_id": pf.id, "cash": pf.cash, "method": pf.method,
                                          "weights": {codes[h.company_id]: h.weight for h in sorted(pf.holdings, key=lambda h: codes[h.company_id])}},
    }


def stage_commit(db, run, ctx, progress):
    ds = ctx["dataset"]
    rec_type = {"baseline": "forecast_set", "scenario": "scenario_forecast_set", "hypothetical": "hypothetical_analysis"}.get(run.kind, run.kind)
    c = append(db, rec_type, run.id, forecast_set_payload(db, run, ds))
    db.commit()
    ctx["summary"]["commitment"] = {"seq": c.id, "hash": c.hash, "record_type": rec_type}
    progress(1.0)
