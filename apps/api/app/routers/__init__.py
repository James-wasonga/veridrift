from fastapi import FastAPI

from app.routers import companies, datasets, documents, evidence, firewall, forecasts, health, runs, workspace


def register_routers(app: FastAPI) -> None:
    for r in (health, workspace, datasets, companies, documents, evidence, firewall, runs, forecasts):
        app.include_router(r.router, prefix="/api/v1")
