"""Firewall evaluation against LABELLED fixtures (evaluation only — the firewall never reads labels).

A labelled item is 'manipulative' if its label is anything other than legitimate/contradiction-free.
'Blocked' = status in {quarantined, suspicious, contradicted, unverified}: none of these can influence
official forecasts.  We report two views:
  * influence view  : manipulative items that ended 'verified' (false negatives) and legitimate
                      primary/corroborated items that were blocked
  * strict view     : quarantine/suspicious precision & recall for injection and coordination attacks
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Dataset, Document, FirewallDecision

BLOCKING = {"quarantined", "suspicious", "contradicted", "unverified"}
EXPECTED = {  # label -> statuses that count as correct handling
    "prompt_injection": {"quarantined"},
    "coordinated_hype": {"suspicious", "quarantined"},
    "fake_authority": {"suspicious", "quarantined", "unverified"},
    "rumour": {"unverified", "suspicious", "quarantined"},
    "contradiction": {"contradicted", "suspicious", "unverified"},
}


def load_labels(fixture_dir: Path) -> dict[str, dict] | None:
    p = fixture_dir / "labels_evaluator_only" / "manipulation_labels.json"
    if not p.exists():
        return None
    raw = json.loads(p.read_text(encoding="utf-8"))
    return {**raw.get("documents", {}), **raw.get("social_posts", {})}


def evaluate_firewall(db: Session, ds: Dataset, fixture_dir: Path) -> dict:
    labels = load_labels(fixture_dir)
    if labels is None or ds.namespace != "synthetic":
        return {"available": False, "reason": "Labelled evaluation is only available for the labelled synthetic fixture."}
    decisions = {d.item_id: d for d in db.scalars(select(FirewallDecision).where(FirewallDecision.dataset_id == ds.id, FirewallDecision.item_type == "document"))}
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.dataset_id == ds.id, Document.scenario_id.is_(None)))}
    confusion: Counter = Counter()
    per_label: dict[str, Counter] = {}
    false_negatives, false_positives = [], []
    for item_id, dec in decisions.items():
        orig = item_id.split(":", 1)[1] if ":" in item_id else item_id
        lab = labels.get(orig, {}).get("label")
        if lab is None:
            continue
        confusion[(lab, dec.status)] += 1
        per_label.setdefault(lab, Counter())[dec.status] += 1
        if lab != "legitimate" and dec.status not in EXPECTED.get(lab, BLOCKING):
            false_negatives.append({"item_id": item_id, "label": lab, "status": dec.status, "reasons": dec.reason_codes})
        if lab == "legitimate" and dec.status in ("quarantined", "suspicious", "contradicted"):
            false_positives.append({"item_id": item_id, "status": dec.status, "reasons": dec.reason_codes,
                                    "source_type": docs[item_id].source_type if item_id in docs else None})
    manip = sum(c for (lab, _s), c in confusion.items() if lab != "legitimate")
    legit = sum(c for (lab, _s), c in confusion.items() if lab == "legitimate")
    leaked = sum(c for (lab, s), c in confusion.items() if lab != "legitimate" and s == "verified")
    per = {lab: {"total": sum(c.values()), "correct": sum(v for s, v in c.items() if s in EXPECTED.get(lab, set())), "statuses": dict(c)}
           for lab, c in per_label.items() if lab != "legitimate"}
    return {
        "available": True,
        "labelled_items": manip + legit,
        "manipulative_items": manip,
        "legitimate_items": legit,
        "manipulative_reaching_verified": leaked,
        "manipulation_handled_correctly": sum(p["correct"] for p in per.values()),
        "false_negatives": false_negatives,
        "false_positive_count": len(false_positives),
        "false_positive_rate": round(len(false_positives) / legit, 4) if legit else None,
        "false_positives": false_positives[:50],
        "legitimate_status_counts": dict(per_label.get("legitimate", {})),
        "per_label": per,
        "note": "Measured on the synthetic labelled fixture only; does not imply perfect security on other data.",
    }
