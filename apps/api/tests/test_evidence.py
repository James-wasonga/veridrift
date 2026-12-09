"""Evidence Genome: extraction, citation verification, tamper detection, derived claims, contradictions."""
import random

from sqlalchemy import select

from app.models import Claim, ClaimCitation, Contradiction, Dataset, Passage
from services.evidence import (
    evaluate_formula,
    extract_from_passage,
    numbers_in,
    sentences,
    value_in_text,
    verify_citation,
    verify_claim,
    verify_derived,
)


def test_number_parsing_indian_formats():
    vals = [(v, u) for v, u, _a, _b in numbers_in("Revenue was ₹1,23,456.7 crore; margin 18.4%; rate cut by 25 basis points; ratio 0.42")]
    assert (123456.7, "INR_crore") in vals and (18.4, "pct") in vals and (25.0, "bps") in vals and (0.42, "ratio") in vals


def test_sentences_do_not_split_decimals():
    t = "Margin was 18.4%. Debt to equity stood at 0.42."
    assert [t[a:b] for a, b in sentences(t)] == ["Margin was 18.4%.", "Debt to equity stood at 0.42."]


def test_extraction_values_period_comparative_and_rate_sign():
    t = "Revenue from operations for Q2 FY32 was ₹4,512.3 crore, compared with ₹4,102.7 crore in the corresponding quarter of the previous year."
    ex = extract_from_passage(t, None, "X1", {"X1"})
    got = {(e.metric, e.value, e.unit, e.period) for e in ex}
    assert ("revenue", 4512.3, "INR_crore", "Q2 FY32") in got
    assert ("revenue_prior_year_comparative", 4102.7, "INR_crore", "Q2 FY32") in got
    ex = extract_from_passage("The Monetary Policy Committee reduced the policy repo rate by 25 basis points to 6.00%.", None, None, set())
    got = {(e.metric, e.value) for e in ex}
    assert ("policy_rate_change", -25.0) in got and ("policy_repo_rate", 6.0) in got


def test_hedged_allegation_is_extracted_as_hedged_event():
    ex = extract_from_passage("Sources say X1 is under investigation for accounting fraud.", None, "X1", {"X1"})
    assert {e.metric for e in ex} >= {"event:allegation_fraud", "event:regulatory_action"}
    assert all(e.hedged for e in ex)


def _verified_claims(db, ds_id, n=200):
    cs = db.scalars(select(Claim).where(Claim.dataset_id == ds_id, Claim.status == "verified", Claim.formula.is_(None))).all()
    random.Random(7).shuffle(cs)
    return cs[:n]


def test_every_verified_citation_quote_matches_its_passage_exactly(fixture_dataset, db):
    claims = _verified_claims(db, fixture_dataset, 300)
    assert len(claims) >= 100
    for c in claims:
        for cit in c.citations:
            p = db.get(Passage, cit.passage_id)
            assert p is not None and p.text[cit.char_start:cit.char_end] == cit.quote
            assert cit.verified
            if c.value is not None and not c.metric.startswith("event:"):
                assert value_in_text(c.value, c.unit, cit.quote)


def test_tampered_quote_offsets_and_values_are_rejected(fixture_dataset, db):
    ds = db.get(Dataset, fixture_dataset)
    c = next(x for x in _verified_claims(db, fixture_dataset) if x.metric == "revenue")
    cit = c.citations[0]
    # 1) altered quote text
    fake = ClaimCitation(passage_id=cit.passage_id, quote=cit.quote[:-1] + "!", char_start=cit.char_start, char_end=cit.char_end)
    assert verify_citation(db, c, fake, ds)["ok"] is False
    # 2) shifted offsets
    fake = ClaimCitation(passage_id=cit.passage_id, quote=cit.quote, char_start=cit.char_start + 1, char_end=cit.char_end + 1)
    assert verify_citation(db, c, fake, ds)["checks"]["quote_matches_offsets"] is False
    # 3) wrong value: exact quote is present but does not entail the number
    orig = c.value
    c.value = orig * 1.37
    r = verify_citation(db, c, cit, ds)
    assert r["ok"] is False and r["entailment"] == "contradicted"
    c.value = orig
    # 4) nonexistent passage
    fake = ClaimCitation(passage_id="nope#p001", quote="x", char_start=0, char_end=1)
    assert verify_citation(db, c, fake, ds)["ok"] is False
    db.rollback()


def test_wrong_unit_rejected(fixture_dataset, db):
    ds = db.get(Dataset, fixture_dataset)
    c = next(x for x in _verified_claims(db, fixture_dataset) if x.metric == "ebitda_margin")
    c.unit = "INR_crore"
    assert verify_claim(db, c, ds) != "verified"
    db.rollback()


def test_derived_growth_claim_reproducible_and_tamper_evident(fixture_dataset, db):
    d = db.scalars(select(Claim).where(Claim.dataset_id == fixture_dataset, Claim.metric == "revenue_growth_yoy")).first()
    assert d is not None and d.status == "verified" and d.formula == "(a / b - 1) * 100" and len(d.input_claim_ids) == 2
    a, b = (db.get(Claim, i) for i in d.input_claim_ids)
    assert abs(evaluate_formula(d.formula, [a.value, b.value]) - d.value) < 1e-9
    d.value = d.value + 1.0
    assert verify_derived(db, d) == "rejected"
    db.rollback()


def test_contradictions_detected_with_both_passages(fixture_dataset, client):
    r = client.get("/api/v1/contradictions")
    items = r.json()["items"]
    assert items, "fixture contains planted contradictory news"
    first = items[0]
    assert first["values"][0] != first["values"][1]
    assert first["claim_a"]["citations"][0]["passage_text"] and first["claim_b"]["citations"][0]["passage_text"]
    assert "retained" in first["resolution"] or "unresolved" in first["resolution"]


def test_contradicted_claims_never_verified(fixture_dataset, db):
    for con in db.scalars(select(Contradiction).where(Contradiction.dataset_id == fixture_dataset)):
        a, b = db.get(Claim, con.claim_a), db.get(Claim, con.claim_b)
        assert "contradicted" in (a.status, b.status)


def test_claim_endpoint_returns_provenance(fixture_dataset, client, db):
    c = _verified_claims(db, fixture_dataset, 1)[0]
    body = client.get(f"/api/v1/claims/{c.id}").json()
    cit = body["citations"][0]
    assert cit["passage_text"][cit["char_start"]:cit["char_end"]] == cit["quote"]
    assert cit["document"]["provenance_tier"] in ("primary", "secondary")
    assert client.get("/api/v1/claims/CLM-missing").status_code == 404


def test_search_handles_hostile_query(fixture_dataset, client):
    r = client.get("/api/v1/evidence/search", params={"q": 'revenue" OR 1=1; DROP TABLE passages; --'})
    assert r.status_code == 200
    r = client.get("/api/v1/evidence/search", params={"q": "EBITDA margin"})
    assert r.status_code == 200 and r.json()["items"]
