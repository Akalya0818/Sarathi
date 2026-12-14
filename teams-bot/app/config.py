"""Fail-closed configuration for the isolated Microsoft Teams bot service."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class TeamsBotSettings(BaseSettings):
    """Settings loaded from teams-bot/.env with fail-closed security defaults."""

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[1] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    teams_bot_host: str = Field(default="127.0.0.1")
    teams_bot_port: int = Field(default=3978, ge=1, le=65535)
    teams_app_mode: Literal["local_playground", "production"] = Field(
        default="production"
    )
    teams_allow_unauthenticated_playground: bool = Field(default=False)

    teams_bot_id: str = Field(default="")
    teams_bot_secret: SecretStr | None = Field(default=None)
    teams_tenant_id: str = Field(default="")
    teams_allowed_tenant_ids: str = Field(default="")
    teams_allowed_service_url_suffixes: str = Field(
        default=".botframework.com,.teams.microsoft.com,.trafficmanager.net"
    )

    def allowed_tenants(self) -> set[str]:
        """Return configured allowlisted Entra tenant IDs (if any)."""
        tenants = {t.strip().lower() for t in self.teams_allowed_tenant_ids.split(",") if t.strip()}
        if self.teams_tenant_id.strip():
            tenants.add(self.teams_tenant_id.strip().lower())
        return tenants

    def allowed_service_url_suffixes(self) -> tuple[str, ...]:
        """Return normalized allowed HTTPS serviceUrl hostname suffixes."""
        return tuple(
            s.strip().lower()
            for s in self.teams_allowed_service_url_suffixes.split(",")
            if s.strip()
        )

    max_message_chars: int = Field(default=2000, ge=100, le=10000)
    dedup_max_entries: int = Field(default=1024, ge=16, le=100000)
    dedup_ttl_seconds: int = Field(default=3600, ge=10, le=86400)

    rag_backend_url: str = Field(default="http://127.0.0.1:8000")
    teams_service_id: str = Field(default="sarathi-teams-bot")
    teams_service_secret: SecretStr | None = Field(default=None)
    rag_poll_interval_seconds: float = Field(default=0.4, ge=0.1, le=5.0)
    rag_total_timeout_seconds: float = Field(default=45.0, ge=5.0, le=120.0)
    rag_integration_enabled: bool = Field(default=True)

    @model_validator(mode="after")
    def validate_security_boundaries(self) -> TeamsBotSettings:
        """Enforce loopback-only playground mode and fail-closed production auth."""
        host = self.teams_bot_host.strip().lower()
        if self.teams_allow_unauthenticated_playground:
            if self.teams_app_mode != "local_playground":
                raise ValueError(
                    "TEAMS_ALLOW_UNAUTHENTICATED_PLAYGROUND=true is forbidden in production mode"
                )
            if host not in _LOOPBACK_HOSTS:
                raise ValueError(
                    "Unauthenticated Playground mode requires loopback binding (127.0.0.1)"
                )

        if self.teams_app_mode == "production":
            secret = (
                self.teams_bot_secret.get_secret_value().strip()
                if self.teams_bot_secret
                else ""
            )
            if not self.teams_bot_id.strip() or not secret:
                raise ValueError(
                    "Production mode requires TEAMS_BOT_ID and TEAMS_BOT_SECRET (fail-closed)"
                )
        return self


@lru_cache(maxsize=1)
def get_teams_bot_settings() -> TeamsBotSettings:
    """Return cached TeamsBotSettings."""
    return TeamsBotSettings()
