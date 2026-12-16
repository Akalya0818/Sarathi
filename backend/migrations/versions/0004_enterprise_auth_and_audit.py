"""Enterprise identity mappings, shared conversation audiences, and security audit log.

Revision ID: 0004_enterprise_auth_and_audit
Revises: 0003_entities_and_episodes
Create Date: 2026-12-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_enterprise_auth_and_audit"
down_revision = "0003_entities_and_episodes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "principals",
        sa.Column("is_disabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    op.create_table(
        "entra_identity_mappings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("oid", sa.String(64), nullable=False),
        sa.Column(
            "principal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("principals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role_name", sa.String(32), nullable=False, server_default="reader"),
        sa.Column("is_disabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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
        sa.UniqueConstraint("tenant_id", "oid", name="uq_entra_tid_oid"),
    )
    op.create_index(
        "ix_entra_identity_principal",
        "entra_identity_mappings",
        ["principal_id", "is_disabled"],
    )

    op.create_table(
        "shared_conversation_audiences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tenant_id", sa.String(64), nullable=False),
        sa.Column("conversation_id", sa.String(256), nullable=False),
        sa.Column("conversation_type", sa.String(32), nullable=False),
        sa.Column(
            "workspace_id",
            sa.String(64),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "allowed_scopes",
            postgresql.ARRAY(sa.String(64)),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "allowed_sources",
            postgresql.ARRAY(sa.String(32)),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "tenant_id", "conversation_id", "workspace_id", name="uq_shared_conv_audience"
        ),
    )
    op.create_index(
        "ix_shared_conv_lookup",
        "shared_conversation_audiences",
        ["tenant_id", "conversation_id", "revoked_at"],
    )

    op.create_table(
        "security_audit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column(
            "principal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("principals.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("tenant_id", sa.String(64), nullable=True),
        sa.Column("workspace_id", sa.String(64), nullable=True),
        sa.Column("reason", sa.String(256), nullable=False),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_security_audit_created",
        "security_audit_events",
        ["created_at", "event_type"],
    )
    op.create_index(
        "ix_security_audit_principal",
        "security_audit_events",
        ["principal_id", "created_at"],
    )

    op.execute("ALTER TABLE shared_conversation_audiences ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE shared_conversation_audiences FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY sarathi_workspace_isolation ON shared_conversation_audiences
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

    op.execute(
        """
        GRANT SELECT, INSERT, UPDATE, DELETE ON
            entra_identity_mappings,
            shared_conversation_audiences,
            security_audit_events
        TO sarathi_app;
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS sarathi_workspace_isolation ON shared_conversation_audiences;"
    )
    op.drop_table("security_audit_events")
    op.drop_table("shared_conversation_audiences")
    op.drop_table("entra_identity_mappings")
    op.drop_column("principals", "is_disabled")
