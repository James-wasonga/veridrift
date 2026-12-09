"""Temporal leakage prevention."""
import pytest
from sqlalchemy import select

from app.models import Dataset, Document
from services.asof import LeakageError, assert_available, document_filter, price_panel, validate_as_of


def test_as_of_after_cutoff_rejected(fixture_dataset, db):
    ds = db.get(Dataset, fixture_dataset)
    with pytest.raises(LeakageError):
        validate_as_of(ds, "2099-01-01")
    assert validate_as_of(ds, None) == ds.cutoff


def test_price_panel_never_contains_future_sessions(fixture_dataset, db):
    ds = db.get(Dataset, fixture_dataset)
    as_of = "2032-06-15"
    panel = price_panel(db, ds, as_of)
    assert str(panel.index.max()) <= as_of
    assert len(panel) > 100


def test_documents_filtered_by_availability(fixture_dataset, db):
    ds = db.get(Dataset, fixture_dataset)
    as_of = "2032-01-10"
    docs = db.scalars(select(Document).where(document_filter(ds, as_of))).all()
    assert docs
    assert all(d.available_at <= f"{as_of}T23:59:59" for d in docs)
    later = db.scalars(select(Document).where(Document.dataset_id == ds.id, Document.available_at > f"{as_of}T23:59:59")).all()
    assert later and not set(d.id for d in later) & set(d.id for d in docs)


def test_company_endpoint_respects_as_of(client, fixture_dataset):
    r = client.get("/api/v1/companies/SYN-A01", params={"as_of": "2032-01-10"})
    assert r.status_code == 200
    body = r.json()
    assert max(p["session"] for p in body["prices"]) <= "2032-01-10"
    assert all(d["available_at"] <= "2032-01-10T23:59:59" for d in body["documents"])
    r = client.get("/api/v1/companies/SYN-A01", params={"as_of": "2099-01-01"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "leakage_guard"


def test_assert_available_raises():
    with pytest.raises(LeakageError):
        assert_available(["2030-01-02T00:00:01"], "2030-01-01")
