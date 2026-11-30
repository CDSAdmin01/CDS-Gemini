from fastapi.staticfiles import StaticFiles
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from app.routers import marketing, doc_governance, solutions, studio, advisor, discovery, environments, partners, products

app = FastAPI(
    title="CDS Governance-First Marketplace Control Plane",
    version="1.0.0",
    description="Control Plane API & GUI for intent-driven catalog discovery, partner co-sell onboarding, multi-cloud governance, and Unity Catalog.",
)

app.include_router(marketing.router)
app.include_router(doc_governance.router)
app.include_router(solutions.router)
app.include_router(studio.router)
app.include_router(advisor.router)
app.include_router(products.router)
app.include_router(discovery.router)
app.include_router(environments.router)
app.include_router(partners.router)

STATIC_DIR = Path(__file__).parent / "static"


@app.get("/ui", include_in_schema=False)
def marketplace_ui() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/partners", include_in_schema=False)
def partner_portal_ui() -> FileResponse:
    return FileResponse(STATIC_DIR / "partners.html")


@app.get("/health", tags=["Operations"])
def health_check() -> dict[str, str]:
    return {"status": "healthy", "service": "cds-control-plane"}

app.mount("/static", StaticFiles(directory="static"), name="static")
