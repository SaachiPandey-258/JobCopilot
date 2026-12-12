"""FastAPI application entry point."""

import logging
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.agent.router import router as agent_router
from app.auth.router import router as auth_router
from app.core.config import settings
from app.core.logging import configure_logging, request_id_var
from app.db.session import check_db_health
from app.fit.router import router as fit_router
from app.internships.router import router as internships_router
from app.onboarding.router import router as onboarding_router
from app.resumes.router import router as resumes_router
from app.retrieval.router import router as retrieval_router
from app.tracker.router import router as tracker_router

configure_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="JobCopilot API",
    version="0.1.0",
    description="Human-in-the-loop internship copilot API.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
app.include_router(auth_router)
app.include_router(agent_router)
app.include_router(fit_router)
app.include_router(onboarding_router)
app.include_router(resumes_router)
app.include_router(retrieval_router)
app.include_router(internships_router)
app.include_router(tracker_router)


@app.middleware("http")
async def request_id_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Attach a unique request ID to logs and response headers."""
    req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    token = request_id_var.set(req_id)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        logger.info("%s %s -> %s", request.method, request.url.path, response.status_code)
        return response
    finally:
        request_id_var.reset(token)


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness endpoint."""
    return {"status": "ok"}


@app.get("/health/ready")
async def health_ready() -> dict[str, str]:
    """Readiness endpoint verifying Postgres connectivity."""
    db_ok = await check_db_health()
    return {"status": "ok" if db_ok else "degraded", "database": "ok" if db_ok else "unreachable"}
