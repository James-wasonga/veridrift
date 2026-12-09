"""CLI: import a dataset.  python scripts/ingest.py --source fixture|official [--force]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from app.bootstrap import run_migrations  # noqa: E402
from app.db import session_scope  # noqa: E402
from app.routers.datasets import run_import  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["fixture", "official"], required=True)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    run_migrations()
    with session_scope() as db:
        out = run_import(db, a.source, a.force, actor="cli")
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
