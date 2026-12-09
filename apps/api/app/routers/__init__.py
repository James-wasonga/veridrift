from fastapi import FastAPI

from app.routers import companies, datasets, documents, evidence, firewall, health, workspace


def register_routers(app: FastAPI) -> None:
    for r in (health, workspace, datasets, companies, documents, evidence, firewall):
        app.include_router(r.router, prefix="/api/v1")
