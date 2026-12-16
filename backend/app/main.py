"""FastAPI application entrypoint and health endpoints."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import sessionmaker

from app.api.routes import router as api_v1_router
from app.config import Settings, get_settings
from app.db import build_engine, check_database_health
from app.generation.orchestrator import QueryJobManager
from app.jobs.worker import DurableWorkerService
from app.llm_health import check_llm_health


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()
    engine = build_engine(cfg.database_url)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    worker_service = DurableWorkerService(session_factory, cfg)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        worker_service.start()
        try:
            yield
        finally:
            worker_service.stop(timeout=5.0)

    app = FastAPI(
        title="Sarathi RAG Demo API",
        version="0.2.0",
        docs_url="/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.query_jobs = QueryJobManager()
    app.state.sync_worker = worker_service
    app.state.embedding_provider = None
    app.state.reranker = None
    app.state.llm_provider = None

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @app.middleware("http")
    async def security_and_correlation_middleware(request: Request, call_next):
        cl_hdr = request.headers.get("content-length")
        if cl_hdr:
            try:
                if int(cl_hdr) > 1_048_576:
                    return JSONResponse(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        content={"detail": "Request payload exceeds 1 MB limit"},
                    )
            except ValueError:
                pass
        corr_id = request.headers.get("X-Correlation-ID", "").strip() or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = corr_id[:64]
        return response

    app.include_router(api_v1_router)

    @app.get("/health/live")
    def health_live() -> dict[str, str]:
        """Liveness probe without secrets."""
        return {"status": "alive", "mode": cfg.app_mode}

    @app.get("/health/ready")
    def health_ready() -> JSONResponse:
        """Readiness probe verifying PostgreSQL, pgvector, runtime role, and LLM config."""
        db_health = check_database_health(engine)
        llm_health = check_llm_health(cfg)

        db_ok = db_health.connected and db_health.pgvector_installed and db_health.role_is_safe
        ready = db_ok
        http_code = status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE

        payload = {
            "status": "ready" if ready else "degraded",
            "mode": cfg.app_mode,
            "hardware_profile": cfg.hardware_profile,
            "database": {
                "connected": db_health.connected,
                "pgvector_installed": db_health.pgvector_installed,
                "pgvector_version": db_health.pgvector_version,
                "runtime_role": db_health.runtime_role,
                "role_is_safe": db_health.role_is_safe,
                "detail": db_health.detail,
            },
            "llm": {
                "provider": llm_health.provider,
                "model": llm_health.model,
                "status": llm_health.status,
                "synthetic_only_guard": llm_health.synthetic_only_guard,
                "detail": llm_health.detail,
            },
            "worker": {
                "scheduler_enabled": cfg.sync_scheduler_enabled,
                "running": worker_service.is_running,
            },
        }
        return JSONResponse(status_code=http_code, content=payload)

    return app


app = create_app()
