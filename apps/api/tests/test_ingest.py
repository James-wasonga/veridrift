"""Ingestion: manifest, rejection of unsafe/future/invalid rows, schema adaptivity, upload safety."""
import io
import json
import zipfile

import pytest

from services.ingest import IngestError, ingest_directory, map_columns


def _write(dirp, name, text):
    p = dirp / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def test_fixture_manifest(fixture_dataset, db):
    from app.models import Dataset

    d = db.get(Dataset, fixture_dataset)
    m = d.manifest
    assert d.namespace == "synthetic"
    assert m["cutoff"] == d.cutoff
    # evaluator-only material is never read
    assert any("sealed_evaluator_only" in f for f in m["excluded_evaluator_only_files"])
    assert all("sealed" not in f["rel"] and "label" not in f["rel"] for f in m["files"])
    assert all(len(f["sha256"]) == 64 for f in m["files"])
    assert m["documents"]["after_cutoff"] > 0  # future documents rejected
    assert "SYNTHETIC" in " ".join(m["warnings"])
    assert m["companies"]["missing_sector"]  # missing sector surfaced, not invented


def test_reimport_is_idempotent(fixture_dataset, db):
    from app.routers.datasets import run_import

    out = run_import(db, "fixture")
    assert out["created"] is False
    assert out["dataset"]["id"] == fixture_dataset


def test_rejects_future_invalid_duplicate_rows(tmp_path, db):
    _write(tmp_path, "info_manifest.json", json.dumps({"cutoff": "2030-01-03"}))
    _write(tmp_path, "px.csv", "Ticker,Trade Date,Close Price,Vol\n"
           "X1,2030-01-01,10,5\nX1,2030-01-02,11,5\nX1,2030-01-02,12,5\nX1,2030-01-03,-1,5\nX1,not-a-date,9,5\n"
           "X1,2030-01-06,13,5\nX2,2030-01-01,20,1\nX2,2030-01-02,21,1\nX2,2030-01-03,22,1\n")
    _write(tmp_path, "news.jsonl", json.dumps({"headline": "X1 update", "body": "X1 revenue rose.", "published_at": "2030-01-02T10:00:00"}) + "\n"
           + json.dumps({"headline": "late", "body": "X2 future news", "published_at": "2030-02-01T10:00:00"}) + "\n")
    res = ingest_directory(db, tmp_path, "official")
    m = res.manifest
    rc = m["rejected_counts"]
    assert rc["after_cutoff"] == 1 and rc["non_positive_price"] == 1
    assert rc["duplicate_company_session"] == 1 and rc["unparseable_date"] == 1
    assert m["benchmark"]["is_proxy"] is True and m["benchmark"]["official"] is False
    assert m["documents"]["accepted"] == 1 and m["documents"]["after_cutoff"] == 1
    # schema adaptivity: Ticker/Trade Date/Close Price mapped
    pf = next(f for f in m["files"] if f["rel"] == "px.csv")
    assert pf["mapping"]["code"] == "Ticker" and pf["mapping"]["close"] == "Close Price"
    db.rollback()


def test_wide_price_table_and_undated_text(tmp_path, db):
    _write(tmp_path, "closes.csv", "date,AA1,BB2,CC3\n2030-01-01,1,2,3\n2030-01-02,1.1,2.1,3.1\n")
    _write(tmp_path, "docs/AA1_note.txt", "AA1 note without a date.")
    res = ingest_directory(db, tmp_path, "official")
    assert res.manifest["companies"]["equities"] == 3
    assert res.manifest["documents"]["undated"] == 1
    db.rollback()


def test_mixed_namespace_rejected(tmp_path, db):
    _write(tmp_path, "x_manifest.json", json.dumps({"namespace": "synthetic"}))
    _write(tmp_path, "p.csv", "code,date,close\nA,2030-01-01,1\n")
    with pytest.raises(IngestError, match="namespace mismatch"):
        ingest_directory(db, tmp_path, "official")


def test_no_price_table_is_actionable_error(tmp_path, db):
    _write(tmp_path, "x.csv", "foo,bar\n1,2\n")
    with pytest.raises(IngestError, match="schema_map"):
        ingest_directory(db, tmp_path, "official")


def test_map_columns_override():
    m = map_columns(["sym", "d", "px"], {"code": "sym", "date": "d", "close": "px"})
    assert m == {"code": "sym", "date": "d", "close": "px"}


def _zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_upload_rejects_zip_slip(client, fixture_dataset):
    data = _zip({"../../evil.csv": "code,date,close\nA,2030-01-01,1\n"})
    r = client.post("/api/v1/datasets/upload", files={"file": ("d.zip", data, "application/zip")}, data={"namespace": "official"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "unsafe_path"


def test_upload_rejects_non_zip_and_bad_types(client, fixture_dataset):
    r = client.post("/api/v1/datasets/upload", files={"file": ("d.csv", b"a,b", "text/csv")})
    assert r.status_code == 415
    r = client.post("/api/v1/datasets/upload", files={"file": ("d.zip", _zip({"run.exe": "MZ"}), "application/zip")})
    assert r.status_code == 400 and r.json()["error"]["code"] == "unsupported_file"
    r = client.post("/api/v1/datasets/upload", files={"file": ("d.zip", b"not a zip", "application/zip")})
    assert r.status_code == 415


def test_dataset_endpoints(client, fixture_dataset):
    r = client.get(f"/api/v1/datasets/{fixture_dataset}/manifest")
    assert r.status_code == 200 and r.json()["manifest"]["dataset_id"] == fixture_dataset
    r = client.get("/api/v1/companies")
    assert r.status_code == 200
    items = r.json()["items"]
    assert sum(1 for i in items if i["kind"] == "equity") == 24
    assert any(i["sector"] == "UNKNOWN" and not i["sector_declared"] for i in items)
