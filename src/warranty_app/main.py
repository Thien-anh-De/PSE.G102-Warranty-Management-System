import asyncio
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from src.warranty_app.config import get_config
from src.warranty_app.routers.ticket_router import router as ticket_router
from src.warranty_app.routers.portal_router import router as portal_router
from src.warranty_app.routers.workflow_router import router as workflow_router
from src.warranty_app.dependencies import get_business_services, get_storage_mode
from src.warranty_core.services.email_service import SMTPEmailService
from src.warranty_core.services.sla_scheduler import run_daily_0800_scheduler

config = get_config()
logger = logging.getLogger(__name__)


def _dispatch_daily_sla_email() -> None:
    recipient = os.getenv("SLA_ADMIN_EMAIL", "").strip()
    if not recipient:
        logger.error("SLA_ADMIN_EMAIL is missing; daily SLA email was not sent.")
        return
    for services in get_business_services():
        if not services.sla.dispatch_daily_0800_email(recipient):
            logger.error("Daily 08:00 SLA email was rejected by the mail service.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler_task = None
    scheduler_setting = os.getenv("SLA_SCHEDULER_ENABLED")
    if scheduler_setting is None:
        scheduler_enabled = (
            get_storage_mode() == "postgresql"
            and bool(os.getenv("SMTP_HOST", "").strip())
            and bool(os.getenv("SLA_ADMIN_EMAIL", "").strip())
        )
    else:
        scheduler_enabled = scheduler_setting.strip().lower() in {"1", "true", "yes"}
    if scheduler_enabled:
        if get_storage_mode() != "postgresql":
            raise RuntimeError("The daily SLA scheduler requires PostgreSQL storage.")
        if SMTPEmailService.from_environment() is None:
            raise RuntimeError("Configure SMTP settings before enabling the SLA scheduler.")
        if not os.getenv("SLA_ADMIN_EMAIL", "").strip():
            raise RuntimeError("Configure SLA_ADMIN_EMAIL before enabling the SLA scheduler.")
        scheduler_task = asyncio.create_task(
            run_daily_0800_scheduler(_dispatch_daily_sla_email),
            name="daily-0800-sla-email",
        )
    try:
        yield
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()
            try:
                await scheduler_task
            except asyncio.CancelledError:
                pass

app = FastAPI(
    title=config.app_name,
    version=config.app_version,
    lifespan=lifespan,
)

app.include_router(ticket_router, prefix=config.api_prefix)
app.include_router(portal_router, prefix=config.api_prefix)
app.include_router(workflow_router, prefix=config.api_prefix)


@app.get("/health", tags=["Health"])
def health_check() -> dict:
    return {"status": "ok", "module": "ticket-intake"}


# Next.js static export and the API share one origin, including in the demo.
frontend_directory = Path(__file__).resolve().parents[2] / "frontend" / "out"
if frontend_directory.is_dir():
    app.mount("/", StaticFiles(directory=frontend_directory, html=True), name="customer-portal")
