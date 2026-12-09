"""Counterfactual Shock Lab.

A judge submits arbitrary text (+ optional affected companies, structured magnitude and organiser scenario metadata).
The item is persisted, screened by the same Signal Firewall as the corpus, and analysed in an ISOLATED scenario branch
(scenario_id-scoped documents/claims, a separate run, separate forecasts/portfolio).  The baseline run is never modified.

Decision policy (generic — no keyword-specific outcomes):
  quarantined / suspicious                  -> rejected in every mode (poisoned content is never analysed)
  official mode, firewall status verified   -> accepted: scenario forecast + portfolio
  official mode, unverified / contradicted  -> pending verification: baseline unchanged; hypothetical analysis offered
  hypothetical mode, not poisoned           -> analysed as explicit assumptions, labelled HYPOTHETICAL, never official
Provenance is server-assigned: only metadata carrying a valid HMAC from the organiser key is an authenticated scenario.

Scenario features map events onto inputs of the SAME walk-forward-validated model (event counts, fundamentals,
price-shock-derived momentum/relative strength), so probability changes come from validated coefficients; where an
input has no calibrated mapping the change is reported as uncalibrated sensitivity only.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from collections import defaultdict

import numpy as np
import pandas as pd
from sqlalchemy import select

from app.config import get_settings
from app.models import (
    AuditEvent,
    Claim,
    Company,
    Dataset,
    Document,
    FeedItem,
    FirewallDecision,
    Forecast,
    Passage,
    Portfolio,
    Run,
    Shock,
)
from services import evidence, firewall
from services.features import PRICE_FEATURES, feature_panel, load_panels
from services.forecast import MODEL_VERSION, bootstrap_uncertainty, feature_snapshot, predict_latest, run_forecast
from services.forecast_stage import evidence_ids_for, target_text
from services.ledger import append as ledger_append
from services.portfolio_stage import build_portfolio, estimate_rate_sensitivity
from services.runs import create_run
from services.sanitize import sanitize, segment_passages

SHOCK_VERSION = "shock-1.0"
STRUCTURED_EVENT_TYPES = ("rate_change", "price_shock", "company_event")
DEFAULT_RATE_SENSITIVITY = -0.02  # per +100 bps, explicit stress assumption when history is insufficient


# ------------------------------------------------------------------ organiser scenario authentication
def scenario_message(text: str, affected: list[str], event: dict | None, scenario_ref: str, issued_at: str) -> str:
    return json.dumps({"text_sha256": hashlib.sha256(text.encode()).hexdigest(), "affected": sorted(affected), "event": event or {},
                       "scenario_ref": scenario_ref, "issued_at": issued_at}, sort_keys=True, separators=(",", ":"))


def sign_scenario(key: str, text: str, affected: list[str], event: dict | None, scenario_ref: str, issued_at: str) -> str:
    return hmac.new(key.encode(), scenario_message(text, affected, event, scenario_ref, issued_at).encode(), hashlib.sha256).hexdigest()


def verify_scenario(text: str, affected: list[str], event: dict | None, meta: dict | None) -> tuple[bool, str]:
    if not meta:
        return False, "no organiser scenario metadata supplied"
    key = get_settings().effective_signing_key
    if not key:
        return False, "scenario signing key not configured on this server"
    sig = str(meta.get("signature") or "")
    exp = sign_scenario(key, text, affected, event, str(meta.get("scenario_ref") or ""), str(meta.get("issued_at") or ""))
    if hmac.compare_digest(sig, exp):
        return True, "valid organiser HMAC-SHA256 signature over text hash, affected ids, event and scenario reference"
    return False, "organiser metadata present but signature invalid (treated as unauthenticated)"


# ------------------------------------------------------------------ creation
def create_shock(db, baseline: Run, text: str, claimed_source_type: str, affected: list[str], event: dict | None, scenario_meta: dict | None,
                 mode: str, actor: str) -> Shock:
    ds = db.get(Dataset, baseline.dataset_id)
    known = {c.code for c in db.scalars(select(Company).where(Company.dataset_id == ds.id, Company.kind == "equity"))}
    unknown = sorted(set(affected) - known)
    if unknown:
        raise ValueError(f"unknown company ids: {unknown[:5]}")
    authenticated, basis = verify_scenario(text, affected, event, scenario_meta)
    shock_id = f"shk-{uuid.uuid4().hex[:12]}"
    fi = FeedItem(id=f"fi-{shock_id[4:]}", dataset_id=ds.id, scenario_id=shock_id, content=text, source_type=(claimed_source_type or "unspecified")[:40],
                  provenance={"tier": "authenticated_scenario" if authenticated else "unauthenticated_submission", "authenticated": authenticated,
                              "basis": basis, "claimed_source_type": claimed_source_type, "note": "provenance is server-assigned; the claimed source type is not trusted"},
                  submitted_by=actor[:40], status="pending")
    db.add(fi)
    db.flush()
    cfg = {k: v for k, v in (baseline.config or {}).items() if k in ("horizon", "constraints")}
    cfg.update({"shock_id": shock_id, "affected": sorted(affected), "event": event or None, "authenticated": authenticated, "backtest": False,
                "council": bool((baseline.config or {}).get("council", True)), "bundle_companies": [], "council_companies": [], "portfolio": True})
    run = create_run(db, ds, baseline.as_of, baseline.companies, cfg, kind="scenario" if mode == "official" else "hypothetical",
                     scenario_id=shock_id, parent_run_id=baseline.id)
    sh = Shock(id=shock_id, baseline_run_id=baseline.id, scenario_run_id=run.id, feed_item_id=fi.id, mode=mode, status="queued",
               decision={"provenance": fi.provenance})
    db.add(sh)
    db.add(AuditEvent(actor=actor, action="shock_submitted", target=shock_id,
                      details={"baseline_run_id": baseline.id, "mode": mode, "authenticated": authenticated, "affected": sorted(affected), "chars": len(text)}))
    db.flush()
    return sh


# ------------------------------------------------------------------ stage 1: firewall
def stage_shock_screen(db, run, ctx, progress):
    ds = ctx["dataset"]
    sh = db.get(Shock, run.scenario_id)
    fi = db.get(FeedItem, sh.feed_item_id)
    sh.status = "screening"
    db.commit()
    affected = list(run.config.get("affected") or [])
    comps = {c.code: c for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    authenticated = bool(run.config.get("authenticated"))
    st = sanitize(fi.content)
    doc_id = f"{sh.id}:item"
    doc = Document(id=doc_id, dataset_id=ds.id, company_id=comps[affected[0]].id if len(affected) == 1 else None, scenario_id=sh.id,
                   source_type="organizer_scenario" if authenticated else "judge_submission",
                   source_name="Authenticated organiser scenario" if authenticated else "Judge submission (unauthenticated)",
                   title=f"Shock Lab item {sh.id}", event_date=run.as_of, available_at=f"{run.as_of}T23:59:00",
                   hash=hashlib.sha256(fi.content.encode()).hexdigest(), raw_text=fi.content, clean_text=st.clean,
                   meta={"hidden_segments": st.hidden_segments, "had_html": st.had_html, "zero_width_count": st.zero_width_count,
                         "claimed_source_type": fi.source_type, "affected": affected, "truncated": st.truncated},
                   origin_file="shock_lab", firewall_status="pending")
    db.add(doc)
    for i, (a, b) in enumerate(segment_passages(st.clean)):
        t = st.clean[a:b]
        db.add(Passage(id=f"{doc_id}#p{i + 1:03d}", document_id=doc_id, ordinal=i + 1, locator=f"paragraph {i + 1}", char_start=a, char_end=b,
                       text=t, hash=hashlib.sha256(t.encode()).hexdigest()))
    db.flush()
    progress(0.2)
    firewall.screen_documents(db, ds, scenario_id=sh.id)
    evidence.extract_dataset_claims(db, ds, scenario_id=sh.id)
    evidence.verify_dataset_claims(db, ds, scenario_id=sh.id)
    progress(0.6)
    firewall.assess_signals(db, ds, scenario_id=sh.id, doc_ids=[doc_id])
    db.flush()
    db.refresh(doc)
    dec = db.scalars(select(FirewallDecision).where(FirewallDecision.item_id == doc_id).order_by(FirewallDecision.id.desc())).first()
    fw_status = doc.firewall_status
    claims = db.scalars(select(Claim).where(Claim.scenario_id == sh.id)).all()
    id_to_code = {c.id: c.code for c in comps.values()}
    # entity resolution: supplied ids + ids named in verified scenario claims
    resolved = sorted(set(affected) | {id_to_code[c.company_id] for c in claims if c.company_id and c.status in ("verified", "uncertain")})
    if sh.mode == "hypothetical":
        proceed = fw_status not in ("quarantined", "suspicious")
        outcome = "hypothetical" if proceed else "rejected"
    else:
        proceed = fw_status == "verified"
        outcome = "accepted" if proceed else ("pending_verification" if fw_status in ("unverified", "contradicted") else "rejected")
    reasons = list(dec.reason_codes) if dec else []
    explanation = {
        "accepted": "Verified scenario input: analysed in an isolated scenario branch. The baseline is unchanged.",
        "pending_verification": "The item could not be verified from an authenticated or independent primary source, so it cannot change "
                                "official forecasts or the portfolio. You can run an explicitly hypothetical analysis instead.",
        "rejected": "The item was blocked by the Signal Firewall (unsafe, manipulative or suspicious). Baseline probabilities and "
                    "allocations are unchanged.",
        "hypothetical": "HYPOTHETICAL analysis: the item's statements are treated as assumptions, not facts. Results are not official.",
    }[outcome]
    fi.status, fi.document_id = fw_status, doc_id
    sh.decision = {**(sh.decision or {}), "outcome": outcome, "firewall_status": fw_status, "reason_codes": reasons, "explanation": explanation,
                   "firewall_score": dec.score if dec else None, "document_id": doc_id, "resolved_companies": resolved,
                   "claims": [{"id": c.id, "company_code": id_to_code.get(c.company_id), "metric": c.metric, "value": c.value, "unit": c.unit,
                               "status": c.status, "statement": c.statement} for c in claims],
                   "structured_event_applied": bool(run.config.get("event")) and proceed, "version": SHOCK_VERSION}
    run.config = {**run.config, "bundle_companies": resolved, "council_companies": resolved if proceed else []}
    ctx["shock"] = sh
    ctx["stop"] = not proceed
    ctx["scenario_claims"] = [c for c in claims if c.status == "verified" or (sh.mode == "hypothetical" and c.status == "uncertain")]
    ctx["resolved"] = resolved
    sh.status = "analysing" if proceed else outcome
    db.commit()
    progress(1.0)


# ------------------------------------------------------------------ stage 2: scenario forecast
def _price_shock_features(close: pd.DataFrame, volume: pd.DataFrame, bench: pd.Series, shocks: dict[str, float], market_move: float) -> pd.DataFrame:
    c2 = close.copy()
    for code, r in shocks.items():
        if code in c2.columns:
            c2.iloc[-1, c2.columns.get_loc(code)] *= (1 + r)
    b2 = bench.copy()
    b2.iloc[-1] *= (1 + market_move)
    fp = feature_panel(c2, volume, b2)
    return pd.DataFrame({k: fp[k].iloc[-1] for k in PRICE_FEATURES})


def scenario_adjustments(db, ds, run, ctx, X0: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, list[dict]], list[str]]:
    X1 = X0.copy()
    adj: dict[str, list[dict]] = defaultdict(list)
    notes: list[str] = []
    comps = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    codes = list(X0.index)
    price_shocks: dict[str, float] = defaultdict(float)
    market_move = 0.0
    rate_bps = 0.0
    for c in ctx["scenario_claims"]:
        code = comps.get(c.company_id)
        if c.metric.startswith("event:") and code in X1.index:
            col = "evt_pos" if c.polarity == "positive" else "evt_neg" if c.polarity == "negative" else None
            if col:
                X1.loc[code, col] += 1
                adj[code].append({"input": col, "change": "+1", "source": c.id, "basis": f"{c.metric[6:]} event in verified scenario evidence",
                                  "calibrated": True})
        elif c.metric == "ebitda_margin" and code in X1.index and c.value is not None:
            adj[code].append({"input": "fund_margin", "change": f"{X1.loc[code, 'fund_margin']} -> {c.value}", "source": c.id, "calibrated": True})
            X1.loc[code, "fund_margin"] = c.value
        elif c.metric == "debt_to_equity" and code in X1.index and c.value is not None:
            adj[code].append({"input": "fund_de", "change": f"{X1.loc[code, 'fund_de']} -> {c.value}", "source": c.id, "calibrated": True})
            X1.loc[code, "fund_de"] = c.value
        elif c.metric == "policy_rate_change" and c.value is not None:
            rate_bps += float(c.value)
        else:
            notes.append(f"{c.id} ({c.metric}) has no calibrated mapping into the forecast model; shown as evidence only")
    ev = run.config.get("event") or {}
    affected = run.config.get("affected") or []
    if ev:
        t = ev.get("type")
        if t == "rate_change" and ev.get("bps") is not None:
            if rate_bps:
                notes.append(f"structured magnitude {float(ev['bps']):+.0f} bps used; the rate change stated in the text is not added again")
            rate_bps = float(ev["bps"])
        elif t == "price_shock" and ev.get("pct") is not None:
            for code in affected:
                price_shocks[code] += float(ev["pct"]) / 100.0
            notes.append(f"explicit stress assumption: immediate {float(ev['pct']):+.1f}% price move for {', '.join(affected)}")
        elif t == "company_event" and ev.get("polarity") in ("positive", "negative"):
            col = "evt_pos" if ev["polarity"] == "positive" else "evt_neg"
            for code in affected:
                if code in X1.index:
                    X1.loc[code, col] += 1
                    adj[code].append({"input": col, "change": "+1", "source": "structured event", "basis": ev.get("event") or "company event",
                                      "calibrated": True})
    close, volume, bench, _b = load_panels(db, ds, run.as_of)
    if rate_bps:
        rets = close.pct_change(fill_method=None)
        sens = estimate_rate_sensitivity(db, ds, run.as_of, rets, list(close.index))
        for code in codes:
            per100 = (sens or {}).get("per_100bps", {}).get(code, DEFAULT_RATE_SENSITIVITY)
            price_shocks[code] += float(np.clip(per100 * rate_bps / 100.0, -0.3, 0.3))
        market_move = float(np.mean([price_shocks[c] for c in codes]))
        notes.append(f"rate change {rate_bps:+.0f} bps mapped to immediate price moves via "
                     + ((sens or {}).get("basis") or f"explicit assumption {DEFAULT_RATE_SENSITIVITY:+.0%} per +100 bps"))
    if price_shocks:
        F = _price_shock_features(close, volume, bench, dict(price_shocks), market_move)
        for code, r in price_shocks.items():
            if code in X1.index and abs(r) > 1e-12:
                for k in PRICE_FEATURES:
                    X1.loc[code, k] = F.loc[code, k]
                adj[code].append({"input": "price features (momentum, relative strength, drawdown, volatility)", "change": f"price {r:+.2%}",
                                  "source": "rate sensitivity" if rate_bps else "structured price shock", "calibrated": True})
    return X1, adj, notes


def stage_shock_forecast(db, run, ctx, progress):
    if ctx.get("stop"):
        return
    ds = ctx["dataset"]
    horizon = int(run.config.get("horizon", 20))
    res = run_forecast(db, ds, run.as_of, horizon)
    if not res.get("available"):
        raise RuntimeError(f"forecast model unavailable: {res.get('reason')}")
    db.delete(res["evaluation"])  # identical to the baseline evaluation; not duplicated
    db.flush()
    progress(0.6)
    comps = {c.code: c for c in db.scalars(select(Company).where(Company.dataset_id == ds.id))}
    base = {f.company_id: f for f in db.scalars(select(Forecast).where(Forecast.run_id == run.parent_run_id))}
    X0 = res["latest_X"]
    p0 = predict_latest(res["panel"], res["fit"], X0)
    drift = max((abs(float(p0.loc[k, "p"]) - base[comps[k].id].probability) for k in X0.index
                 if comps[k].id in base and base[comps[k].id].probability is not None), default=0.0)
    X1, adj, notes = scenario_adjustments(db, ds, run, ctx, X0)
    p1 = predict_latest(res["panel"], res["fit"], X1)
    u1 = bootstrap_uncertainty(res["panel"], res["fit"], X=X1)
    label = "SCENARIO" if run.kind == "scenario" else "HYPOTHETICAL"
    calibrated_moves = res["fit"]["selected"] != "base_rate"
    for code in run.companies:
        b = base.get(comps[code].id)
        fid = f"fc-{run.id}-{code}"[:80]
        if b is None or b.status != "committed":
            db.add(Forecast(id=fid, run_id=run.id, company_id=comps[code].id, as_of=run.as_of, target=target_text(horizon, res["panel"].bench), horizon=horizon,
                            status="excluded", benchmark_code=res["panel"].bench.get("code", "PROXY-EQW"), model_version=MODEL_VERSION,
                            exclusion_reason=(b.exclusion_reason if b else "not in baseline")))
            continue
        p, u = float(p1.loc[code, "p"]), u1.loc[code]
        db.add(Forecast(id=fid, run_id=run.id, company_id=comps[code].id, as_of=run.as_of, target=target_text(horizon, res["panel"].bench),
                        horizon=horizon, status="committed", probability=round(p, 6), probability_model_raw=round(float(p1.loc[code, "p_raw"]), 6),
                        uncertainty=round(float(u["std"]), 6), ci_low=round(float(u["p05"]), 6), ci_high=round(float(u["p95"]), 6),
                        uncertainty_method=f"date-block bootstrap (B={int(u['draws'])})", direction="outperform" if p >= 0.5 else "underperform",
                        benchmark_code=res["panel"].bench.get("code", "PROXY-EQW"), model_version=MODEL_VERSION, features=feature_snapshot(X1.loc[code]),
                        evidence_ids=sorted(set(evidence_ids_for(res["panel"], code, run.as_of, None)) | {a["source"] for a in adj.get(code, []) if str(a["source"]).startswith("CL")}),
                        scenario_note={"label": label, "shock_id": run.scenario_id, "baseline_forecast_id": b.id, "baseline_probability": b.probability,
                                       "raw_model_delta": round(float(p1.loc[code, "p_raw"] - p0.loc[code, "p_raw"]), 6), "adjustments": adj.get(code, [])}))
    db.commit()
    ctx["forecast"] = res
    ctx["scenario_forecast"] = {"adjustments": dict(adj), "notes": notes, "baseline_reproduction_max_abs_diff": round(drift, 9),
                                "calibrated_moves": calibrated_moves, "selected_model": res["fit"]["selected"],
                                "raw": {k: (float(p0.loc[k, "p_raw"]), float(p1.loc[k, "p_raw"])) for k in X0.index}}
    progress(1.0)


def stage_shock_bundles(db, run, ctx, progress):
    if ctx.get("stop"):
        ctx["bundles"] = {}
        return
    from services.pipeline_stages import stage_bundles

    stage_bundles(db, run, ctx, progress)


def stage_shock_council(db, run, ctx, progress):
    if ctx.get("stop") or not run.config.get("council_companies"):
        ctx["summary"]["council"] = {"skipped": True, "reason": "no accepted scenario companies"}
        return
    from services.pipeline_stages import stage_council

    stage_council(db, run, ctx, progress)


def stage_shock_portfolio(db, run, ctx, progress):
    if ctx.get("stop"):
        return
    comps = {c.id: c.code for c in db.scalars(select(Company).where(Company.dataset_id == run.dataset_id))}
    base_pf = db.scalars(select(Portfolio).where(Portfolio.run_id == run.parent_run_id)).first()
    w_prev = {comps[h.company_id]: h.weight for h in base_pf.holdings} if base_pf else {}
    overrides = base_pf.constraints if base_pf else None
    pf = build_portfolio(db, run, ctx, w_prev=w_prev, overrides=overrides)
    ctx["summary"]["portfolio"] = {"id": pf.id, "cash": pf.cash, "holdings": len(pf.holdings), "method": pf.method, "checks_ok": pf.checks.get("all_ok")}
    progress(1.0)


# ------------------------------------------------------------------ comparison
def _pf_view(pf: Portfolio | None, codes: dict[int, str]) -> dict | None:
    if not pf:
        return None
    return {"id": pf.id, "cash": pf.cash, "weights": {codes[h.company_id]: h.weight for h in pf.holdings},
            "sector_allocation": (pf.metrics or {}).get("sector_allocation"), "checks_ok": (pf.checks or {}).get("all_ok")}


def baseline_fingerprint(db, run_id: str) -> str:
    rows = db.execute(select(Forecast.id, Forecast.probability, Forecast.status).where(Forecast.run_id == run_id).order_by(Forecast.id)).all()
    pf = db.scalars(select(Portfolio).where(Portfolio.run_id == run_id)).first()
    w = sorted((h.company_id, h.weight) for h in pf.holdings) if pf else []
    return hashlib.sha256(json.dumps([list(map(str, r)) for r in rows] + [[str(a), str(b)] for a, b in w] + [str(pf.cash if pf else None)]).encode()).hexdigest()


def stage_shock_compare(db, run, ctx, progress):
    sh = ctx.get("shock") or db.get(Shock, run.scenario_id)
    comps = {c.id: c for c in db.scalars(select(Company).where(Company.dataset_id == run.dataset_id))}
    codes = {k: v.code for k, v in comps.items()}
    base_fc = {codes[f.company_id]: f for f in db.scalars(select(Forecast).where(Forecast.run_id == run.parent_run_id))}
    scen_fc = {codes[f.company_id]: f for f in db.scalars(select(Forecast).where(Forecast.run_id == run.id))}
    base_pf = _pf_view(db.scalars(select(Portfolio).where(Portfolio.run_id == run.parent_run_id)).first(), codes)
    scen_pf = _pf_view(db.scalars(select(Portfolio).where(Portfolio.run_id == run.id)).first(), codes)
    resolved = set(ctx.get("resolved") or [])
    sf = ctx.get("scenario_forecast") or {}
    rows = []
    for code in run.companies:
        b, s = base_fc.get(code), scen_fc.get(code)
        raw = (sf.get("raw") or {}).get(code)
        rows.append({"company_code": code, "sector": comps[next(k for k, v in codes.items() if v == code)].sector or "UNKNOWN", "affected": code in resolved,
                     "baseline_probability": b.probability if b else None, "scenario_probability": s.probability if s else None,
                     "delta": (round(s.probability - b.probability, 6) if (s and b and s.probability is not None and b.probability is not None) else None),
                     "baseline_ci": [b.ci_low, b.ci_high] if b else None, "scenario_ci": [s.ci_low, s.ci_high] if s else None,
                     "raw_model_delta": round(raw[1] - raw[0], 6) if raw else None,
                     "adjustments": (sf.get("adjustments") or {}).get(code, [])})
    rows.sort(key=lambda r: (not r["affected"], -abs(r["delta"] or 0), r["company_code"]))
    changes = []
    if base_pf and scen_pf:
        for code in sorted(set(base_pf["weights"]) | set(scen_pf["weights"])):
            a, b2 = base_pf["weights"].get(code, 0.0), scen_pf["weights"].get(code, 0.0)
            if abs(a - b2) > 1e-6:
                changes.append({"company_code": code, "baseline_weight": a, "scenario_weight": b2, "change": round(b2 - a, 6)})
    stopped = bool(ctx.get("stop"))
    rationale: list[str] = [sh.decision.get("explanation", "")]
    if not stopped:
        if not sf.get("calibrated_moves"):
            rationale.append("The validated model has no reliable skill over the base rate on this dataset, so calibrated probabilities barely move; "
                             "the uncalibrated model sensitivity is shown separately and is not a forecast.")
        rationale += sf.get("notes", [])
        if not any(r["adjustments"] for r in rows):
            rationale.append("No scenario statement mapped onto a model input; probabilities match the baseline.")
    comparison = {
        "shock_id": sh.id, "mode": sh.mode, "label": {"scenario": "SCENARIO (isolated branch)", "hypothetical": "HYPOTHETICAL — not official"}.get(run.kind),
        "baseline_run_id": run.parent_run_id, "scenario_run_id": None if stopped else run.id, "outcome": sh.decision.get("outcome"),
        "decision": sh.decision, "affected": sorted(resolved), "baseline_unchanged": True,
        "baseline_reproduction_max_abs_diff": sf.get("baseline_reproduction_max_abs_diff"),
        "companies": rows if not stopped else [{**r, "scenario_probability": r["baseline_probability"], "delta": 0.0, "adjustments": []} for r in rows],
        "portfolio": {"baseline": base_pf, "scenario": scen_pf if not stopped else base_pf, "changes": changes if not stopped else []},
        "changed_evidence": [c for c in sh.decision.get("claims", []) if c["status"] in ("verified", "uncertain")] if not stopped else [],
        "rationale": [r for r in rationale if r],
    }
    sh.comparison = comparison
    sh.status = "completed" if not stopped else sh.status
    if stopped:
        c = ledger_append(db, "shock_decision", sh.id, {"shock_id": sh.id, "baseline_run_id": run.parent_run_id, "outcome": sh.decision.get("outcome"),
                                                         "firewall_status": sh.decision.get("firewall_status"), "reason_codes": sh.decision.get("reason_codes"),
                                                         "feed_item_sha256": hashlib.sha256(db.get(FeedItem, sh.feed_item_id).content.encode()).hexdigest()})
        ctx["summary"]["commitment"] = {"seq": c.id, "hash": c.hash, "record_type": "shock_decision"}
    ctx["summary"]["shock"] = {"id": sh.id, "outcome": sh.decision.get("outcome"), "changed": sum(1 for r in rows if (r["delta"] or 0) != 0) if not stopped else 0}
    db.add(AuditEvent(actor="system", action=f"shock_{sh.decision.get('outcome')}", target=sh.id, details={"scenario_run_id": run.id}))
    db.commit()
    progress(1.0)


def stage_shock_commit(db, run, ctx, progress):
    if ctx.get("stop"):
        return
    from services.ledger import stage_commit

    stage_commit(db, run, ctx, progress)
