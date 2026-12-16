"""Durable PostgreSQL job queue, scheduler state, query jobs, and persistent replay/dedup.

Revision ID: 0005_durable_jobs_and_reliability
Revises: 0004_enterprise_auth_and_audit
Create Date: 2026-12-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_durable_jobs"
down_revision = "0004_enterprise_auth_and_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sync_status",
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "sync_status",
        sa.Column("interval_seconds", sa.Integer(), nullable=False, server_default="900"),
    )
    op.add_column(
        "sync_status",
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column("index_jobs", sa.Column("source_type", sa.String(32), nullable=True))
    op.add_column("index_jobs", sa.Column("idempotency_key", sa.String(128), nullable=True))
    op.add_column(
        "index_jobs",
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "index_jobs",
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="4"),
    )
    op.add_column("index_jobs", sa.Column("lease_owner", sa.String(128), nullable=True))
    op.add_column(
        "index_jobs",
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "index_jobs",
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "index_jobs",
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "index_jobs",
        sa.Column(
            "cancel_requested",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_index(
        "ix_index_jobs_claim",
        "index_jobs",
        ["status", "next_run_at", "lease_expires_at"],
    )
    op.create_index(
        "ix_index_jobs_idempotency",
        "index_jobs",
        ["workspace_id", "idempotency_key"],
    )

    op.create_table(
        "query_jobs",
        sa.Column("query_id", sa.String(64), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.String(64),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "principal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("principals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("question_hash", sa.String(64), nullable=False),
        sa.Column("stage", sa.String(32), nullable=False, server_default="routing"),
        sa.Column(
            "llm_dispatched", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("response_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("packet_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_query_jobs_ws_principal",
        "query_jobs",
        ["workspace_id", "principal_id", "created_at"],
    )
    op.create_index("ix_query_jobs_stage", "query_jobs", ["stage", "created_at"])

    op.execute("ALTER TABLE query_jobs ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE query_jobs FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY sarathi_workspace_isolation ON query_jobs
        USING (
            workspace_id = NULLIF(current_setting('app.workspace_id', true), '')
            AND NULLIF(current_setting('app.scope_keys', true), '') IS NOT NULL
        )
        WITH CHECK (
            workspace_id = NULLIF(current_setting('app.workspace_id', true), '')
            AND NULLIF(current_setting('app.scope_keys', true), '') IS NOT NULL
        );
        """
    )

    op.create_table(
        "service_nonces",
        sa.Column("nonce", sa.String(128), primary_key=True),
        sa.Column("service_id", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_service_nonces_expires", "service_nonces", ["expires_at"])

    op.create_table(
        "teams_activity_dedup",
        sa.Column("tenant_id", sa.String(64), primary_key=True),
        sa.Column("conversation_id", sa.String(256), primary_key=True),
        sa.Column("activity_id", sa.String(256), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_teams_activity_expires", "teams_activity_dedup", ["expires_at"])

    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE, DELETE ON
            query_jobs,
            service_nonces,
            teams_activity_dedup
        TO sarathi_app;
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS sarathi_workspace_isolation ON query_jobs;")
    op.drop_table("teams_activity_dedup")
    op.drop_table("service_nonces")
    op.drop_table("query_jobs")
    op.drop_index("ix_index_jobs_idempotency", table_name="index_jobs")
    op.drop_index("ix_index_jobs_claim", table_name="index_jobs")
    op.drop_column("index_jobs", "cancel_requested")
    op.drop_column("index_jobs", "next_run_at")
    op.drop_column("index_jobs", "heartbeat_at")
    op.drop_column("index_jobs", "lease_expires_at")
    op.drop_column("index_jobs", "lease_owner")
    op.drop_column("index_jobs", "max_attempts")
    op.drop_column("index_jobs", "attempt_count")
    op.drop_column("index_jobs", "idempotency_key")
    op.drop_column("index_jobs", "source_type")
    op.drop_column("sync_status", "next_run_at")
    op.drop_column("sync_status", "interval_seconds")
    op.drop_column("sync_status", "enabled")
