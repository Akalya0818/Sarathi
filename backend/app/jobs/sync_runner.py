"""Reliable end-to-end source synchronization and incremental indexing runner."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.chunking.service import chunk_workspace_records
from app.chunking.token_budget import DualTokenizerBudgeter, HFJsonTokenizer
from app.config import Settings
from app.connectors.base import BaseConnector
from app.connectors.ingestion import (
    build_builtin_fixture_scope,
    build_live_github_synthetic_scope,
    build_live_jira_synthetic_scope,
    build_live_teams_graph_scope,
    run_connector_ingestion,
)
from app.delivery.episodes import build_workspace_episodes
from app.embeddings.indexing import index_workspace_chunks
from app.embeddings.provider import EmbeddingProvider
from app.storage.models import SourceRecord, SyncStatus
from app.storage.rls import set_rls_context


def _default_connector_and_scope(
    settings: Settings,
    workspace_id: str,
    source_type: str,
) -> tuple[BaseConnector, dict]:
    if (
        source_type == "github"
        and workspace_id == "demo-payment"
        and settings.github_connector_mode == "live_synthetic"
    ):
        return build_live_github_synthetic_scope(settings, workspace_id)
    if (
        source_type == "jira"
        and workspace_id == "demo-payment"
        and settings.jira_connector_mode == "live_synthetic"
    ):
        return build_live_jira_synthetic_scope(settings, workspace_id)
    if (
        source_type == "teams"
        and workspace_id == "demo-payment"
        and settings.teams_connector_mode == "live"
    ):
        return build_live_teams_graph_scope(settings, workspace_id)
    return build_builtin_fixture_scope(workspace_id, source_type)


def run_reliable_sync_job(
    session_factory: sessionmaker[Session],
    *,
    settings: Settings,
    workspace_id: str,
    scope_keys: tuple[str, ...],
    source_type: str,
    embedding_provider: EmbeddingProvider,
    budgeter: DualTokenizerBudgeter | None = None,
    connector_override: BaseConnector | None = None,
    scope_override: object | None = None,
    post_ingest_hook: Callable[[], None] | None = None,
    existing_job_id: uuid.UUID | None = None,
    now: datetime | None = None,
) -> tuple[int, int]:
    """Execute ingestion -> chunking -> embeddings/FTS -> episodes without premature watermarks."""
    ts = now or datetime.now(UTC)
    if scope_override is not None:
        scope = scope_override
        connector = connector_override
    else:
        connector, scope = _default_connector_and_scope(settings, workspace_id, source_type)
        if connector_override is not None:
            connector = connector_override

    prev_last_success: datetime | None = None
    prev_cursor: str | None = None
    with session_factory() as session:
        with session.begin():
            set_rls_context(session, workspace_id, scope_keys)
            sync_row = session.execute(
                select(SyncStatus).where(
                    SyncStatus.workspace_id == workspace_id,
                    SyncStatus.source_type == source_type,
                )
            ).scalar_one_or_none()
            if sync_row is not None:
                prev_last_success = sync_row.last_success_at
                prev_cursor = sync_row.cursor

    try:
        ingest_res = run_connector_ingestion(
            session_factory,
            workspace_id=workspace_id,
            scope_keys=scope_keys,
            connector=connector,
            scope=scope,
            existing_job_id=existing_job_id,
        )

        if post_ingest_hook is not None:
            post_ingest_hook()

        tok_budgeter = budgeter or DualTokenizerBudgeter(
            HFJsonTokenizer(settings.dense_model),
            HFJsonTokenizer(settings.reranker_model),
        )
        chunk_res = chunk_workspace_records(
            session_factory,
            workspace_id=workspace_id,
            scope_keys=scope_keys,
            budgeter=tok_budgeter,
        )
        index_res = index_workspace_chunks(
            session_factory,
            workspace_id=workspace_id,
            scope_keys=scope_keys,
            provider=embedding_provider,
            expected_table=settings.embedding_table,
            expected_dimension=settings.dense_dimension,
        )

        with session_factory() as session:
            with session.begin():
                set_rls_context(session, workspace_id, scope_keys)
                build_workspace_episodes(
                    session, workspace_id=workspace_id, scope_keys=scope_keys
                )
                active_count = (
                    session.execute(
                        select(func.count())
                        .select_from(SourceRecord)
                        .where(
                            SourceRecord.workspace_id == workspace_id,
                            SourceRecord.source_type == source_type,
                            SourceRecord.is_deleted.is_(False),
                        )
                    ).scalar()
                    or 0
                )
                sync_row = session.execute(
                    select(SyncStatus).where(
                        SyncStatus.workspace_id == workspace_id,
                        SyncStatus.source_type == source_type,
                    )
                ).scalar_one_or_none()
                if sync_row is not None:
                    sync_row.last_success_at = ts
                    sync_row.last_error = None
                    sync_row.record_count = int(active_count)

        total_items = int(
            getattr(ingest_res, "total_records", 0)
            or getattr(chunk_res, "chunks_created", 0)
            or 0
        )
        processed_items = int(
            getattr(index_res, "indexed_count", 0)
            or getattr(ingest_res, "total_records", 0)
            or 0
        )
        return total_items, processed_items
    except Exception as exc:
        with session_factory() as session:
            with session.begin():
                set_rls_context(session, workspace_id, scope_keys)
                sync_row = session.execute(
                    select(SyncStatus).where(
                        SyncStatus.workspace_id == workspace_id,
                        SyncStatus.source_type == source_type,
                    )
                ).scalar_one_or_none()
                if sync_row is not None:
                    sync_row.last_success_at = prev_last_success
                    sync_row.cursor = prev_cursor
                    sync_row.last_error = str(exc)[:500]
        raise
