"""FastAPI + Microsoft Teams SDK entrypoint for Sarathi Teams Bot (127.0.0.1:3978)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from importlib.metadata import version

import uvicorn
from fastapi import FastAPI
from microsoft_teams.api import MessageActivity
from microsoft_teams.apps import ActivityContext, App
from microsoft_teams.apps.http import FastAPIAdapter

from app.config import TeamsBotSettings, get_teams_bot_settings
from app.handlers.messages import handle_message_activity
from app.services.activity_deduplication import ActivityDeduplicator
from app.services.rag_client import SarathiRagClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("sarathi.teams_bot")


def create_teams_bot_app(
    settings: TeamsBotSettings | None = None,
) -> tuple[FastAPI, App, ActivityDeduplicator]:
    """Build the isolated FastAPI + microsoft-teams-apps App with fail-closed auth."""
    cfg = settings or get_teams_bot_settings()
    dedup = ActivityDeduplicator(
        max_entries=cfg.dedup_max_entries,
        ttl_seconds=cfg.dedup_ttl_seconds,
    )
    service_secret = (
        cfg.teams_service_secret.get_secret_value().strip()
        if cfg.teams_service_secret
        else ""
    )
    rag_client = (
        SarathiRagClient(
            base_url=cfg.rag_backend_url,
            service_id=cfg.teams_service_id,
            service_secret=service_secret,
            poll_interval_seconds=cfg.rag_poll_interval_seconds,
            total_timeout_seconds=cfg.rag_total_timeout_seconds,
        )
        if cfg.rag_integration_enabled
        else None
    )

    fastapi_app: FastAPI
    teams_app: App

    @asynccontextmanager
    async def _lifespan(_app: FastAPI):
        await teams_app.initialize()
        try:
            yield
        finally:
            await teams_app.stop()

    is_prod = cfg.teams_app_mode == "production"
    fastapi_app = FastAPI(
        title="Sarathi Teams Bot",
        version="0.1.0",
        docs_url=None if is_prod else "/docs",
        redoc_url=None,
        openapi_url=None if is_prod else "/openapi.json",
        lifespan=_lifespan,
    )
    adapter = FastAPIAdapter(app=fastapi_app)

    app_kwargs: dict = {
        "http_server_adapter": adapter,
        "dangerously_allow_unauthenticated_requests": (
            cfg.teams_allow_unauthenticated_playground
        ),
    }
    if cfg.teams_bot_id.strip():
        app_kwargs["client_id"] = cfg.teams_bot_id.strip()
    if cfg.teams_bot_secret is not None:
        secret_val = cfg.teams_bot_secret.get_secret_value().strip()
        if secret_val:
            app_kwargs["client_secret"] = secret_val
    if cfg.teams_tenant_id.strip():
        app_kwargs["tenant_id"] = cfg.teams_tenant_id.strip()

    teams_app = App(**app_kwargs)

    @teams_app.on_message
    async def _on_message(ctx: ActivityContext[MessageActivity]) -> None:
        await handle_message_activity(
            ctx,
            settings=cfg,
            deduplicator=dedup,
            rag_client=rag_client,
        )

    @fastapi_app.get("/health/live")
    def health_live() -> dict[str, str]:
        """Liveness probe without exposing secrets or message data."""
        return {"status": "alive", "mode": cfg.teams_app_mode}

    @fastapi_app.get("/health/ready")
    def health_ready() -> dict[str, object]:
        """Readiness probe reporting auth enforcement and SDK version."""
        return {
            "status": "ready",
            "mode": cfg.teams_app_mode,
            "auth_enforced": not cfg.teams_allow_unauthenticated_playground,
            "bot_configured": bool(cfg.teams_bot_id.strip()),
            "sdk_package": "microsoft-teams-apps",
            "sdk_version": version("microsoft-teams-apps"),
            "rag_integration_enabled": bool(
                cfg.rag_integration_enabled and bool(service_secret)
            ),
        }

    fastapi_app.state.teams_app = teams_app
    fastapi_app.state.deduplicator = dedup
    fastapi_app.state.rag_client = rag_client
    fastapi_app.state.settings = cfg

    logger.info(
        "teams_bot_initialized host=%s port=%d mode=%s auth_enforced=%s",
        cfg.teams_bot_host,
        cfg.teams_bot_port,
        cfg.teams_app_mode,
        not cfg.teams_allow_unauthenticated_playground,
    )
    return fastapi_app, teams_app, dedup


def main() -> None:
    """Start the Teams bot on loopback host:port via Uvicorn."""
    cfg = get_teams_bot_settings()
    fastapi_app, _, _ = create_teams_bot_app(cfg)
    uvicorn.run(
        fastapi_app,
        host=cfg.teams_bot_host,
        port=cfg.teams_bot_port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
