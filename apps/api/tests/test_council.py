"""Research council: structured validation, retries, failure visibility, caching, runs API, recovery, auth."""
import json
import re

import pytest
from sqlalchemy import select

from app.models import AgentOutput, Dataset, LLMCache, Run
from services.agents import ROLES, baseline_output, validate_output, validate_points
from services.bundle import build_bundle
from services.llm import LLMError, MockProvider, set_provider_override
from services.runs import create_run, execute_run, recover_stale_runs


def _bundle_from(context: str) -> dict:
    return json.loads(re.search(r"<evidence_bundle>\n(.*)\n</evidence_bundle>", context, re.S).group(1))


def good_responder(system, context, task, schema):
    b = _bundle_from(context)
    c = b["claims"][0]
    pt = {"text": c["statement"], "claim_ids": [c["id"]], "kind": "fact"}
    if "ROLE: Judge" in task:
        return {"direction": "no_clear_edge", "thesis": [pt], "accepted": [{"role": "bull", "index": 0}], "rejected": [],
                "disagreements": [{"topic": "growth", "roles": ["bull", "bear"], "resolution": "evidence mixed"}],
                "unresolved_uncertainties": ["limited history"], "beginner_explanation": [pt]}
    return {"stance": "neutral", "summary": "Evidence is mixed.", "arguments": [pt], "counterarguments": [], "uncertainties": ["u"], "missing_evidence": []}


@pytest.fixture()
def ds(fixture_dataset, db):
    return db.get(Dataset, fixture_dataset)


@pytest.fixture(autouse=True)
def _reset_provider():
    yield
    set_provider_override(None)


def _run(db, ds, codes):
    r = create_run(db, ds, None, codes, None)
    db.commit()
    execute_run(r.id)
    db.expire_all()
    return db.get(Run, r.id)


def test_baseline_outputs_pass_validation(ds, db):
    b = build_bundle(db, ds, "SYN-A02", ds.cutoff)
    outs = {r: baseline_output(r, b) for r in ROLES}
    for r in ROLES:
        _clean, errs = validate_output(r, outs[r], b)
        assert errs == [] or r == "forensic" and all("no valid arguments" not in e for e in errs)
    _c, errs = validate_output("judge", baseline_output("judge", b, outs), b)
    assert errs == []


def test_validation_rejects_fabrication(ds, db):
    b = build_bundle(db, ds, "SYN-A02", ds.cutoff)
    allowed = set(b["allowed_claim_ids"])
    vals = {c["id"]: [c["value"]] for c in b["claims"] if c["value"] is not None}
    cid = next(iter(vals))
    pts = [
        {"text": "Revenue grew 999.9% last year.", "claim_ids": [cid], "kind": "fact"},            # invented number
        {"text": "The company looks strong.", "claim_ids": ["CLM-doesnotexist"], "kind": "fact"},  # non-allow-listed id
        {"text": "Margins are healthy.", "claim_ids": [], "kind": "inference"},                    # no premises
        {"text": "There is a 70% probability it beats the index.", "claim_ids": [cid], "kind": "inference"},  # LLM probability
    ]
    ok, errs = validate_points(pts, allowed, vals, "arguments")
    assert ok == [] and len(errs) == 4


def test_llm_path_valid_and_cached(ds, db):
    mock = MockProvider(good_responder)
    set_provider_override(mock)
    run = _run(db, ds, ["SYN-A03"])
    assert run.status == "completed" and run.agents_mode == "llm"
    rows = db.scalars(select(AgentOutput).where(AgentOutput.run_id == run.id)).all()
    assert {r.role for r in rows} == set(ROLES) | {"judge"} and all(r.valid and r.mode == "llm" for r in rows)
    assert sum(r.input_tokens for r in rows) > 0
    calls = mock.calls
    run2 = _run(db, ds, ["SYN-A03"])
    rows2 = db.scalars(select(AgentOutput).where(AgentOutput.run_id == run2.id)).all()
    assert all(r.cache_hit for r in rows2) and mock.calls == calls  # cache keyed by evidence hash/prompt/model
    assert db.scalar(select(LLMCache).limit(1)) is not None


def test_invalid_then_valid_retry(ds, db):
    state = {"n": 0}

    def flaky(system, context, task, schema):
        state["n"] += 1
        if "FAILED VALIDATION" not in task:
            out = good_responder(system, context, task, schema)
            key = "thesis" if "ROLE: Judge" in task else "arguments"
            out[key] = [{"text": "Profit rose 12345.6%.", "claim_ids": ["CLM-fake"], "kind": "fact"}]
            return out
        return good_responder(system, context, task, schema)

    set_provider_override(MockProvider(flaky))
    run = _run(db, ds, ["SYN-A04"])
    rows = db.scalars(select(AgentOutput).where(AgentOutput.run_id == run.id)).all()
    assert all(r.valid and r.attempts == 2 for r in rows)
    assert all(any("not in verified bundle" in e for e in r.validation_errors) for r in rows)


def test_persistently_invalid_fails_visibly_with_labelled_baseline(ds, db):
    set_provider_override(MockProvider(lambda *a: {"stance": "bullish", "summary": "", "arguments": [], "counterarguments": [],
                                                    "uncertainties": [], "missing_evidence": []}))
    run = _run(db, ds, ["SYN-A05"])
    rows = db.scalars(select(AgentOutput).where(AgentOutput.run_id == run.id)).all()
    assert any(r.mode == "failed" and not r.valid for r in rows)
    assert all(r.mode in ("failed", "deterministic_baseline") for r in rows)
    assert run.agents_mode == "deterministic_baseline" or run.agents_mode == "mixed"
    assert run.summary["council"]["failed_calls"] >= 5


def test_provider_error_is_recorded(ds, db):
    def boom(*a):
        raise LLMError("timeout", "LLM request timed out")

    set_provider_override(MockProvider(boom))
    run = _run(db, ds, ["SYN-A06"])
    failed = db.scalars(select(AgentOutput).where(AgentOutput.run_id == run.id, AgentOutput.mode == "failed")).all()
    assert failed and all(any("timeout" in e for e in r.validation_errors) for r in failed)
    assert run.status == "completed"  # visible failure, labelled baseline, run still completes


def test_bundle_never_exposes_quarantined_text(ds, db):
    from app.models import Company, Document

    q = db.scalars(select(Document).where(Document.dataset_id == ds.id, Document.firewall_status == "quarantined")).first()
    code = db.get(Company, q.company_id).code
    b = build_bundle(db, ds, code, ds.cutoff)
    flat = json.dumps(b)
    assert q.clean_text[:40] not in flat
    for f in b["firewall_flags"]:
        if f["status"] == "quarantined":
            assert f["untrusted_excerpt"] is None
    assert all(c["id"] in b["allowed_claim_ids"] for c in b["claims"])


def test_missing_key_means_deterministic_baseline(client, fixture_dataset):
    h = client.get("/api/v1/health").json()
    assert h["llm"]["configured"] is False


def test_runs_api_flow(client, fixture_dataset, db):
    r = client.post("/api/v1/runs", json={"companies": ["SYN-B01"]})
    assert r.status_code == 202
    rid = r.json()["id"]
    assert client.post("/api/v1/runs", json={"companies": ["SYN-B02"]}).status_code == 409
    execute_run(rid)
    body = client.get(f"/api/v1/runs/{rid}").json()
    assert body["status"] == "completed" and body["progress"] == 1.0
    ag = client.get(f"/api/v1/runs/{rid}/agents", params={"company": "SYN-B01"}).json()
    assert {a["role"] for a in ag["items"]} == {"bull", "bear", "quant", "forensic", "judge"}
    assert client.post("/api/v1/runs", json={"as_of": "2099-01-01"}).status_code == 422
    assert client.post("/api/v1/runs", json={"companies": ["NOPE"]}).status_code == 422
    assert client.post("/api/v1/runs", json={"as_of": "not-a-date"}).status_code == 422


def test_stale_running_job_is_requeued(ds, db):
    from datetime import datetime

    r = create_run(db, ds, None, ["SYN-B04"], None)
    r.status, r.heartbeat_at, r.attempts = "running", datetime(2000, 1, 1), 1
    db.commit()
    assert recover_stale_runs() >= 1
    db.expire_all()
    assert db.get(Run, r.id).status == "queued"
    execute_run(r.id)
    db.expire_all()
    assert db.get(Run, r.id).status == "completed"


def test_auth_required_for_mutations(client, fixture_dataset, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("REQUIRE_AUTH", "true")
    monkeypatch.setenv("JUDGE_TOKEN", "judge-secret")
    monkeypatch.setenv("ADMIN_TOKEN", "admin-secret")
    get_settings.cache_clear()
    try:
        assert client.post("/api/v1/runs", json={}).status_code == 401
        assert client.post("/api/v1/runs", json={}, headers={"X-Veridrift-Key": "wrong"}).status_code == 401
        assert client.post("/api/v1/datasets/import", json={"source": "fixture"}, headers={"X-Veridrift-Key": "judge-secret"}).status_code == 403
        assert client.get("/api/v1/health").status_code == 200  # reads stay open
        # Role probe used by the web UI: never reveals a token, distinguishes roles.
        def role(key=None):
            return client.get("/api/v1/auth/session", headers={"X-Veridrift-Key": key} if key else {}).json()["role"]

        assert role() == "public"
        assert role("wrong") == "invalid"
        assert role("judge-secret") == "judge"
        assert role("admin-secret") == "admin"
        assert "secret" not in client.get("/api/v1/auth/session", headers={"X-Veridrift-Key": "admin-secret"}).text
    finally:
        monkeypatch.setenv("REQUIRE_AUTH", "false")
        get_settings.cache_clear()


def test_rejected_requests_cannot_exhaust_the_judge_allowance(client, fixture_dataset, monkeypatch):
    """Behind a shared proxy address, unauthenticated traffic must not lock authorised judges out."""
    from app.config import get_settings
    from app.security import rate_limiter

    monkeypatch.setenv("REQUIRE_AUTH", "true")
    monkeypatch.setenv("JUDGE_TOKEN", "judge-secret")
    monkeypatch.setenv("ADMIN_TOKEN", "admin-secret")
    monkeypatch.setenv("MUTATION_RATE_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    rate_limiter._hits.clear()
    try:
        codes = [client.post("/api/v1/firewall/screen", json={"text": "x"}).status_code for _ in range(5)]
        assert codes[:3] == [401, 401, 401] and codes[3:] == [429, 429]  # rejected attempts are throttled
        ok = client.post("/api/v1/firewall/screen", json={"text": "Quarterly revenue rose 4%."}, headers={"X-Veridrift-Key": "judge-secret"})
        assert ok.status_code not in (401, 429)  # the judge still has a full allowance
    finally:
        monkeypatch.setenv("REQUIRE_AUTH", "false")
        monkeypatch.delenv("MUTATION_RATE_LIMIT_PER_MINUTE", raising=False)
        get_settings.cache_clear()
        rate_limiter._hits.clear()
