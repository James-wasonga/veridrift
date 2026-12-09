from fastapi import FastAPI

from app.routers import health, workspace


def register_routers(app: FastAPI) -> None:
    for r in (health, workspace):
        app.include_router(r.router, prefix="/api/v1")
