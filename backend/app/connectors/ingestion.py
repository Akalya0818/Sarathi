"""Transactional ingestion service with provenance, revisioning, and tombstone handling."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import PROJECT_ROOT
from app.connectors.base import BaseConnector, ConnectorError, ConnectorResult
from app.connectors.github import GitHubFixtureConnector
from app.connectors.jira import JiraFixtureConnector, JiraLiveConnector
from app.connectors.jira_mapping import load_jira_live_mapping
from app.connectors.teams import TeamsFixtureConnector
from app.storage.models import (
    DeliveryEvent,
    IndexJob,
    JiraIssueState,
    SourceRecord,
    SyncStatus,
    Workspace,
)
from app.storage.repository import (
    enqueue_bounded_job,
    tombstone_source_record,
    upsert_source_record_revision,
)
from app.storage.rls import set_rls_context

FIXTURES_ROOT = PROJECT_ROOT / "fixtures"

WORKSPACE_FIXTURE_SCOPES: dict[str, dict[str, Any]] = {
    "demo-payment": {
        "access_scope_key": "payment-reader",
        "project_key": "PAY",
        "repository": "sarathi-demo/payment-gateway",
    },
    "demo-restricted": {
        "access_scope_key": "security-reader",
        "project_key": "SEC",
        "repository": "sarathi-demo/security-vault",
    },
}


@dataclass(frozen=True)
class IngestionOutcome:
    """Summary returned after a source ingestion run."""

    job_id: uuid.UUID
    workspace_id: str
    source_type: str
    mode: str
    is_synthetic: bool
    status: str
    total_records: int
    new_revisions: int
    tombstoned_records: int
    error_message: str | None = None


def build_builtin_fixture_scope(workspace_id: str, source_type: str) -> tuple[BaseConnector, dict]:
    """Return the built-in fixture connector and validated scope for a demo workspace."""
    if workspace_id not in WORKSPACE_FIXTURE_SCOPES:
        raise ConnectorError(f"No built-in fixture scope for workspace '{workspace_id}'")

    meta = WORKSPACE_FIXTURE_SCOPES[workspace_id]
    base_scope = {
        "workspace_id": workspace_id,
        "access_scope_key": meta["access_scope_key"],
        "project_key": meta["project_key"],
        "repository": meta["repository"],
    }

    if source_type == "github":
        return (
            GitHubFixtureConnector(is_builtin_fixture=True),
            {**base_scope, "root_dir": FIXTURES_ROOT / "github" / workspace_id},
        )
    if source_type == "teams":
        ws_dir = FIXTURES_ROOT / "teams" / workspace_id
        return (
            TeamsFixtureConnector(is_builtin_fixture=True),
            {**base_scope, "file_path": ws_dir / "conversations.json", "allowed_root": ws_dir},
        )
    if source_type == "jira":
        ws_dir = FIXTURES_ROOT / "jira" / workspace_id
        return (
            JiraFixtureConnector(is_builtin_fixture=True),
            {**base_scope, "file_path": ws_dir / "issues.json", "allowed_root": ws_dir},
        )
    raise ConnectorError(f"Unsupported source_type: {source_type}")


def build_live_jira_synthetic_scope(
    settings,
    workspace_id: str,
    *,
    since_updated: str | None = None,
    approved_content_hashes: set[str] | None = None,
) -> tuple[JiraLiveConnector, dict[str, Any]]:
    """Build the scoped JiraLiveConnector (live_synthetic) using JIRA_READ_TOKEN only."""
    if workspace_id != "demo-payment":
        raise ConnectorError(
            f"Live synthetic Jira pilot only supports demo-payment, not '{workspace_id}'"
        )
    meta = WORKSPACE_FIXTURE_SCOPES[workspace_id]
    email = settings.jira_user_email.strip()
    token = (
        settings.jira_read_token.get_secret_value().strip()
        if settings.jira_read_token
        else ""
    )
    if not email or not token:
        raise ConnectorError(
            "JIRA_USER_EMAIL and JIRA_READ_TOKEN are required for live_synthetic mode"
        )

    import base64

    auth_hdr = "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode("ascii")
    if settings.jira_auth_mode == "scoped_gateway":
        if not settings.jira_cloud_id.strip():
            raise ConnectorError("JIRA_CLOUD_ID is required for scoped_gateway mode")
        api_base = f"https://api.atlassian.com/ex/jira/{settings.jira_cloud_id.strip()}"
    else:
        if not settings.jira_base_url.strip():
            raise ConnectorError("JIRA_BASE_URL is required for direct_basic mode")
        api_base = settings.jira_base_url.strip().rstrip("/")

    mapping_path = Path(settings.jira_mapping_path) if settings.jira_mapping_path else None
    connector = JiraLiveConnector(
        base_url=api_base,
        auth_header=auth_hdr,
        browse_base_url=settings.jira_base_url.strip() or api_base,
        approved_project_key=settings.jira_project_key.strip() or "PAY",
        mode="live_synthetic",
        mapping_doc=load_jira_live_mapping(mapping_path),
        approved_content_hashes=approved_content_hashes,
    )
    scope: dict[str, Any] = {
        "workspace_id": workspace_id,
        "access_scope_key": meta["access_scope_key"],
        "project_key": settings.jira_project_key.strip() or "PAY",
        "fetch_details": True,
    }
    if since_updated:
        scope["since_updated"] = since_updated
    return connector, scope


def run_connector_ingestion(
    session_factory: sessionmaker[Session],
    *,
    workspace_id: str,
    scope_keys: tuple[str, ...],
    connector: BaseConnector,
    scope: dict[str, Any],
) -> IngestionOutcome:
    """Execute connector.fetch and persist normalized records atomically under RLS."""
    with session_factory() as session:
        with session.begin():
            set_rls_context(session, workspace_id, scope_keys)
            job = enqueue_bounded_job(
                session,
                workspace_id=workspace_id,
                job_type=f"ingest_{connector.source_type}",
            )
            job.status = "running"
            job.started_at = datetime.now(UTC)
            job_id = job.id

    try:
        result: ConnectorResult = connector.fetch(scope)
    except Exception as exc:
        err_msg = str(exc)
        with session_factory() as session:
            with session.begin():
                set_rls_context(session, workspace_id, scope_keys)
                job = session.get(IndexJob, job_id)
                if job is not None:
                    job.status = "failed"
                    job.error_message = err_msg
                    job.finished_at = datetime.now(UTC)
                sync = session.execute(
                    select(SyncStatus).where(
                        SyncStatus.workspace_id == workspace_id,
                        SyncStatus.source_type == connector.source_type,
                    )
                ).scalar_one_or_none()
                if sync is None:
                    sync = SyncStatus(
                        workspace_id=workspace_id,
                        source_type=connector.source_type,
                        mode=connector.mode,
                        last_error=err_msg,
                        record_count=0,
                    )
                    session.add(sync)
                else:
                    sync.mode = connector.mode
                    sync.last_error = err_msg
        raise ConnectorError(err_msg) from exc

    all_synthetic = all(r.is_synthetic for r in result.records) if result.records else (
        connector.mode == "fixture" and getattr(connector, "is_builtin_fixture", False)
    )

    with session_factory() as session:
        with session.begin():
            set_rls_context(session, workspace_id, scope_keys)

            # Server-controlled provenance: if non-synthetic data is ingested in
            # general/unverified mode, mark workspace non-synthetic. In live_synthetic
            # mode, unverified records are quarantined per-revision (is_synthetic=False)
            # and blocked by provenance_guard.
            if not all_synthetic and connector.mode != "live_synthetic":
                ws = session.get(Workspace, workspace_id)
                if ws is not None:
                    ws.is_synthetic = False

            new_revisions = 0
            seen_external_ids: set[str] = set()

            for item in result.records:
                if item.workspace_id != workspace_id:
                    raise ConnectorError("Record workspace_id mismatch")
                if item.access_scope_key not in scope_keys:
                    raise ConnectorError(
                        f"Record scope '{item.access_scope_key}' outside authorized scopes"
                    )

                seen_external_ids.add(item.external_id)
                record, _, created_rev = upsert_source_record_revision(
                    session,
                    workspace_id=workspace_id,
                    source_type=item.source_type,
                    external_id=item.external_id,
                    project_key=item.project_key,
                    title=item.title,
                    access_scope_key=item.access_scope_key,
                    version_hash=item.version_hash,
                    raw_payload=item.raw_payload,
                    normalized_text=item.normalized_text,
                    origin_url=item.origin_url,
                    event_time=item.event_time,
                )
                if created_rev:
                    new_revisions += 1

                if item.jira_snapshot is not None:
                    snap = item.jira_snapshot
                    jira_row = session.execute(
                        select(JiraIssueState).where(
                            JiraIssueState.workspace_id == workspace_id,
                            JiraIssueState.issue_key == snap.issue_key,
                        )
                    ).scalar_one_or_none()
                    if jira_row is None:
                        session.add(
                            JiraIssueState(
                                workspace_id=workspace_id,
                                record_id=record.id,
                                issue_key=snap.issue_key,
                                project_key=snap.project_key,
                                summary=snap.summary,
                                status=snap.status,
                                priority=snap.priority,
                                assignee=snap.assignee,
                                due_date=snap.due_date,
                            )
                        )
                    else:
                        jira_row.summary = snap.summary
                        jira_row.status = snap.status
                        jira_row.priority = snap.priority
                        jira_row.assignee = snap.assignee
                        jira_row.due_date = snap.due_date

                if item.delivery_events:
                    session.execute(
                        delete(DeliveryEvent).where(DeliveryEvent.record_id == record.id)
                    )
                    for ev in item.delivery_events:
                        session.add(
                            DeliveryEvent(
                                workspace_id=workspace_id,
                                record_id=record.id,
                                issue_key=ev.issue_key,
                                event_type=ev.event_type,
                                actor=ev.actor,
                                summary=ev.summary,
                                event_time=ev.event_time,
                                event_metadata=ev.event_metadata,
                            )
                        )

            tombstoned = 0
            if result.authoritative_snapshot:
                existing_records = (
                    session.execute(
                        select(SourceRecord).where(
                            SourceRecord.workspace_id == workspace_id,
                            SourceRecord.source_type == connector.source_type,
                            SourceRecord.is_deleted.is_(False),
                        )
                    )
                    .scalars()
                    .all()
                )
                for rec in existing_records:
                    if rec.external_id not in seen_external_ids:
                        tombstone_source_record(
                            session, workspace_id=workspace_id, record_id=rec.id
                        )
                        tombstoned += 1

            now = datetime.now(UTC)
            if result.authoritative_snapshot:
                active_count = len(seen_external_ids)
            else:
                active_count = len(
                    session.execute(
                        select(SourceRecord.id).where(
                            SourceRecord.workspace_id == workspace_id,
                            SourceRecord.source_type == connector.source_type,
                            SourceRecord.is_deleted.is_(False),
                        )
                    )
                    .scalars()
                    .all()
                )

            sync = session.execute(
                select(SyncStatus).where(
                    SyncStatus.workspace_id == workspace_id,
                    SyncStatus.source_type == connector.source_type,
                )
            ).scalar_one_or_none()
            if sync is None:
                sync = SyncStatus(
                    workspace_id=workspace_id,
                    source_type=connector.source_type,
                    mode=connector.mode,
                    cursor=result.next_cursor,
                    last_success_at=now,
                    last_error=None,
                    record_count=active_count,
                )
                session.add(sync)
            else:
                sync.mode = connector.mode
                sync.cursor = result.next_cursor
                sync.last_success_at = now
                sync.last_error = None
                sync.record_count = active_count

            job = session.get(IndexJob, job_id)
            if job is not None:
                job.status = "completed"
                job.total_items = active_count
                job.processed_items = active_count
                job.finished_at = now

            return IngestionOutcome(
                job_id=job_id,
                workspace_id=workspace_id,
                source_type=connector.source_type,
                mode=connector.mode,
                is_synthetic=all_synthetic,
                status="completed",
                total_records=active_count,
                new_revisions=new_revisions,
                tombstoned_records=tombstoned,
            )


def safe_resolve_custom_fixture(path_str: str) -> Path:
    """Resolve an import path safely."""
    return Path(path_str).resolve()
