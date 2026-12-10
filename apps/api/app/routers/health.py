from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Dataset
from app.security import resolve_role

router = APIRouter(tags=["health"])

_PERMISSIONS = {
    "local": ["read", "run_research", "submit_shock", "screen", "import_dataset", "sign_scenario"],
    "admin": ["read", "run_research", "submit_shock", "screen", "import_dataset", "sign_scenario"],
    "judge": ["read", "run_research", "submit_shock", "screen"],
    "public": ["read"],
    "invalid": ["read"],
}


@router.get("/auth/session")
def auth_session(role: str = Depends(resolve_role)) -> dict:
    """Which role the presented X-Veridrift-Key grants. Never echoes or reveals any token."""
    return {"auth_required": get_settings().require_auth, "role": role, "permissions": _PERMISSIONS[role]}


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    s = get_settings()
    db.execute(text("select 1"))
    datasets = db.scalar(select(func.count()).select_from(Dataset)) or 0
    return {
        "status": "ok",
        "database": "ok",
        "environment": s.app_env,
        "datasets": datasets,
        "llm": {"provider": s.llm_provider, "model": s.llm_model, "configured": s.llm_configured},
        "auth_required": s.require_auth,
        "scenario_signing": "configured" if s.scenario_signing_key else ("development key (insecure, local only)" if s.effective_signing_key else "not configured"),
        "paper_trading_only": True,
        "disclosure": "Educational research on anonymised historical data. Paper simulation only. "
        "Not investment advice. No guaranteed returns.",
    }
