"""Dataset post-processing: firewall -> evidence genome -> relations -> final firewall statuses -> search index."""
from __future__ import annotations

import logging
import time

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import Dataset
from services import evidence, firewall

log = logging.getLogger("veridrift.pipeline")


def process_dataset(db: Session, ds_id: str) -> dict:
    t0 = time.perf_counter()
    ds = db.get(Dataset, ds_id)
    report: dict = {}
    report["screen"] = firewall.screen_documents(db, ds)
    report["claims_extracted"] = evidence.extract_dataset_claims(db, ds)
    report["claim_verification"] = evidence.verify_dataset_claims(db, ds)
    report["derived_claims"] = evidence.derive_growth_claims(db, ds)
    report["contradictions"] = evidence.detect_contradictions(db, ds, firewall.tier_of)
    report["corroborated_claims"] = evidence.corroborate(db, ds, firewall.tier_of)
    report["firewall"] = firewall.assess_signals(db, ds)
    report["search_index"] = rebuild_search_index(db, ds_id)
    report["seconds"] = round(time.perf_counter() - t0, 2)
    ds.manifest = {**ds.manifest, "processing": report, "evidence_version": evidence.EVIDENCE_VERSION, "firewall_version": firewall.FIREWALL_VERSION}
    db.flush()
    log.info("processed dataset %s: %s", ds_id, report)
    return report


def rebuild_search_index(db: Session, ds_id: str) -> int:
    if db.bind.dialect.name != "sqlite":
        return 0  # PostgreSQL uses ILIKE/tsvector at query time
    db.execute(text("DELETE FROM passages_fts WHERE dataset_id = :d"), {"d": ds_id})
    res = db.execute(text(
        "INSERT INTO passages_fts (passage_id, dataset_id, text) "
        "SELECT p.id, d.dataset_id, p.text FROM passages p JOIN documents d ON d.id = p.document_id "
        "WHERE d.dataset_id = :d AND d.source_type != 'price_table' AND d.scenario_id IS NULL"), {"d": ds_id})
    return res.rowcount or 0
