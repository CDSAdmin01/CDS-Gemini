from fastapi.staticfiles import StaticFiles
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from app.routers import onboarding, auth_session
from app.routers import layout as layout_router
from app.routers import marketing, doc_governance, solutions, studio, advisor, discovery, environments, partners, products, config_admin, agents

import asyncio
from contextlib import asynccontextmanager
from app.routers.marketing import dispatch_due_scheduled_posts
from app.services.agent_engine import run_due_agent_jobs


@asynccontextmanager
async def cds_lifespan(app: FastAPI):
    stop_event = asyncio.Event()

    async def _scheduled_post_worker():
        while not stop_event.is_set():
            try:
                await asyncio.to_thread(dispatch_due_scheduled_posts)
                await asyncio.to_thread(run_due_agent_jobs)
            except Exception:
                pass
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=60.0)
            except asyncio.TimeoutError:
                pass

    worker_task = asyncio.create_task(_scheduled_post_worker())
    yield
    stop_event.set()
    await worker_task

app = FastAPI(
    lifespan=cds_lifespan,
    title="CDS Governance-First Marketplace Control Plane",
    version="1.0.0",
    description="Control Plane API & GUI for intent-driven catalog discovery, partner co-sell onboarding, multi-cloud governance, and Unity Catalog.",
)

app.include_router(onboarding.router)
app.include_router(auth_session.router)
app.include_router(layout_router.router)
app.include_router(marketing.router)
app.include_router(doc_governance.router)
app.include_router(solutions.router)
app.include_router(studio.router)
app.include_router(advisor.router)
app.include_router(products.router)
app.include_router(discovery.router)
app.include_router(environments.router)
app.include_router(partners.router)
app.include_router(config_admin.router)
app.include_router(agents.router)

# Alias every /v1/* route under /api/v1/* so studio.html works natively without a separate proxy
from fastapi import APIRouter as _APIRouter
_api_alias_router = _APIRouter(prefix="/api", include_in_schema=False)
for _r in (
    auth_session.router,
    layout_router.router,
    marketing.router,
    doc_governance.router,
    solutions.router,
    studio.router,
    advisor.router,
    products.router,
    discovery.router,
    environments.router,
    partners.router,
    config_admin.router,
    agents.router,
):
    _api_alias_router.include_router(_r)
app.include_router(_api_alias_router)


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

@app.get("/", include_in_schema=False)
def root_redirect():
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/ui")

from fastapi.responses import RedirectResponse

@app.get("/", include_in_schema=False)
def root_landing():
    return RedirectResponse(url="/ui", status_code=302)
