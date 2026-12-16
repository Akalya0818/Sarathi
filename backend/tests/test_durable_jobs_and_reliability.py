"""Module 19A mandatory tests: durable PostgreSQL queue, scheduler, sync, and replay safety."""

from __future__ import annotations

import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete, select

from app.auth.service import ensure_demo_seed_data, issue_demo_token
from app.auth.teams_service import (
    check_and_record_persistent_nonce,
    check_and_record_teams_activity,
    compute_service_signature,
)
from app.config import get_settings
from app.embeddings.provider import BgeSmallOnnxProvider
from app.generation.orchestrator import QueryJobManager
from app.jobs.queue import (
    claim_next_job,
    complete_job,
    compute_backoff_seconds,
    enqueue_due_sync_jobs,
    enqueue_sync_job,
    ensure_sync_schedules,
    fail_or_retry_job,
    renew_job_lease,
    request_job_cancellation,
    run_worker_once,
)
from app.jobs.sync_runner import run_reliable_sync_job
from app.jobs.worker import DurableWorkerService
from app.main import create_app
from app.storage.models import (
    IndexJob,
    Principal,
    QueryJobRecord,
    ServiceNonceRecord,
    SyncStatus,
    TeamsActivityDedup,
)
from app.storage.rls import set_rls_context


def _settings_with_teams():
    return get_settings().model_copy(
        update={
            "teams_service_secret": SecretStr("test-teams-secret-123456"),
            "teams_pilot_user_ids": "user-1",
            "teams_pilot_shared_conversations": "conv-pilot-team",
        }
    )


def test_durable_job_queue_leases_retries_and_fencing():
    settings = get_settings()
    app = create_app(settings)
    with TestClient(app):
        SessionLocal = app.state.session_factory
        now = datetime(2026, 12, 16, 12, 0, 0, tzinfo=UTC)
        idem = f"test-idem-{uuid.uuid4().hex[:8]}"

        with SessionLocal() as db:
            with db.begin():
                ensure_demo_seed_data(db)
                set_rls_context(db, "demo-payment", ("default",))
                job, created = enqueue_sync_job(
                    db,
                    workspace_id="demo-payment",
                    source_type="github",
                    idempotency_key=idem,
                    max_attempts=2,
                    now=now,
                )
                assert created is True
                job_id = job.id
                # Duplicate idempotency key & overlapping active source job prevented
                dup, created2 = enqueue_sync_job(
                    db,
                    workspace_id="demo-payment",
                    source_type="github",
                    idempotency_key=idem,
                    now=now,
                )
                assert created2 is False
                assert dup.id == job_id

                overlap, created3 = enqueue_sync_job(
                    db,
                    workspace_id="demo-payment",
                    source_type="github",
                    idempotency_key=f"other-{uuid.uuid4().hex[:6]}",
                    now=now,
                )
                assert created3 is False
                assert overlap.id == job_id

        try:
            # Competing workers: only one can claim the single queued job
            def _claim(wid: str):
                with SessionLocal() as db:
                    with db.begin():
                        set_rls_context(db, "demo-payment", ("default",))
                        j = claim_next_job(db, worker_id=wid, lease_seconds=30, now=now)
                        return (j.id, j.attempt_count) if j else None

            with ThreadPoolExecutor(max_workers=2) as pool:
                r1, r2 = list(pool.map(_claim, ["worker-a", "worker-b"]))
            winners = [r for r in (r1, r2) if r is not None]
            assert len(winners) == 1
            claimed_id, attempt_1 = winners[0]
            assert claimed_id == job_id
            assert attempt_1 == 1

            # Lease renewal works for active owner and fails for stale worker
            owner_wid = "worker-a" if r1 is not None else "worker-b"
            stale_wid = "worker-b" if r1 is not None else "worker-a"
            with SessionLocal() as db:
                with db.begin():
                    set_rls_context(db, "demo-payment", ("default",))
                    assert renew_job_lease(
                        db,
                        job_id=job_id,
                        worker_id=owner_wid,
                        attempt_count=1,
                        lease_seconds=30,
                        now=now + timedelta(seconds=10),
                    )
                    assert not renew_job_lease(
                        db,
                        job_id=job_id,
                        worker_id=stale_wid,
                        attempt_count=1,
                        lease_seconds=30,
                        now=now + timedelta(seconds=10),
                    )

            # Lease expires -> recovered by new worker; stale worker cannot overwrite
            after_expiry = now + timedelta(seconds=60)
            with SessionLocal() as db:
                with db.begin():
                    set_rls_context(db, "demo-payment", ("default",))
                    reclaimed = claim_next_job(
                        db, worker_id="worker-c", lease_seconds=30, now=after_expiry
                    )
                    assert reclaimed is not None
                    assert reclaimed.id == job_id
                    assert reclaimed.attempt_count == 2

                    assert not complete_job(
                        db,
                        job_id=job_id,
                        worker_id=owner_wid,
                        attempt_count=1,
                        total_items=5,
                        processed_items=5,
                        now=after_expiry,
                    )

                    # Fail at max_attempts -> terminal 'failed'
                    outcome = fail_or_retry_job(
                        db,
                        job_id=job_id,
                        worker_id="worker-c",
                        attempt_count=2,
                        error_message="Simulated transient failure",
                        now=after_expiry,
                        jitter_fn=lambda: 0.5,
                    )
                    assert outcome == "failed"

            # Backoff monotonicity & boundedness
            b1 = compute_backoff_seconds(
                1, base_seconds=5.0, max_seconds=60.0, jitter_fn=lambda: 0.0
            )
            b2 = compute_backoff_seconds(
                2, base_seconds=5.0, max_seconds=60.0, jitter_fn=lambda: 1.0
            )
            b6 = compute_backoff_seconds(
                6, base_seconds=5.0, max_seconds=60.0, jitter_fn=lambda: 1.0
            )
            assert b1 == 5.0
            assert b2 == 12.5
            assert b6 <= 60.0

            # Safe cancellation of queued job
            with SessionLocal() as db:
                with db.begin():
                    set_rls_context(db, "demo-payment", ("default",))
                    q_job, _ = enqueue_sync_job(
                        db,
                        workspace_id="demo-payment",
                        source_type="jira",
                        idempotency_key=f"cancel-{uuid.uuid4().hex[:6]}",
                        now=now,
                    )
                    assert request_job_cancellation(db, job_id=q_job.id, now=now) is True
                    assert q_job.status == "cancelled"
        finally:
            with SessionLocal() as db:
                with db.begin():
                    set_rls_context(db, "demo-payment", ("default",))
                    db.execute(delete(IndexJob).where(IndexJob.workspace_id == "demo-payment"))


def test_scheduler_and_reliable_sync_checkpoint_safety():
    settings = get_settings().model_copy(
        update={
            "github_connector_mode": "fixture",
            "jira_connector_mode": "fixture",
            "teams_connector_mode": "fixture",
        }
    )
    app = create_app(settings)
    with TestClient(app):
        SessionLocal = app.state.session_factory
        emb = BgeSmallOnnxProvider(model_id=settings.dense_model)
        t0 = datetime(2026, 12, 16, 13, 0, 0, tzinfo=UTC)

        with SessionLocal() as db:
            with db.begin():
                ensure_demo_seed_data(db)
                set_rls_context(db, "demo-payment", ("default",))
                db.execute(delete(IndexJob).where(IndexJob.workspace_id == "demo-payment"))
                schedules = ensure_sync_schedules(
                    db, workspace_id="demo-payment", settings=settings, now=t0
                )
                by_src = {s.source_type: s for s in schedules}
                assert by_src["github"].interval_seconds == 900
                assert by_src["jira"].interval_seconds == 300
                assert by_src["teams"].enabled is False
                by_src["github"].next_run_at = t0 + timedelta(seconds=900)
                by_src["jira"].next_run_at = t0 + timedelta(seconds=300)

                # Advance past 5m -> only Jira due; Teams disabled; GitHub not due yet
                due_5m = enqueue_due_sync_jobs(
                    db,
                    workspace_id="demo-payment",
                    settings=settings,
                    now=t0 + timedelta(minutes=6),
                )
                assert [j.source_type for j in due_5m] == ["jira"]
                db.execute(delete(IndexJob).where(IndexJob.workspace_id == "demo-payment"))

        # Partial failure after ingestion must NOT advance last_success_at
        with SessionLocal() as db:
            with db.begin():
                set_rls_context(db, "demo-payment", ("default",))
                row = db.execute(
                    select(SyncStatus).where(
                        SyncStatus.workspace_id == "demo-payment",
                        SyncStatus.source_type == "github",
                    )
                ).scalar_one()
                prev_success = row.last_success_at

        def _boom() -> None:
            raise RuntimeError("Simulated mid-indexing failure")

        with pytest.raises(RuntimeError, match="Simulated mid-indexing failure"):
            run_reliable_sync_job(
                SessionLocal,
                settings=settings,
                workspace_id="demo-payment",
                scope_keys=("payment-reader", "default"),
                source_type="github",
                embedding_provider=emb,
                post_ingest_hook=_boom,
                now=t0 + timedelta(minutes=20),
            )

        with SessionLocal() as db:
            with db.begin():
                set_rls_context(db, "demo-payment", ("default",))
                row = db.execute(
                    select(SyncStatus).where(
                        SyncStatus.workspace_id == "demo-payment",
                        SyncStatus.source_type == "github",
                    )
                ).scalar_one()
                assert row.last_success_at == prev_success
                assert "Simulated mid-indexing failure" in (row.last_error or "")

        # Retry succeeds via run_worker_once without holding DB lock during execution
        with SessionLocal() as db:
            with db.begin():
                set_rls_context(db, "demo-payment", ("default",))
                job, _ = enqueue_sync_job(
                    db,
                    workspace_id="demo-payment",
                    source_type="github",
                    idempotency_key=f"sync-ok-{uuid.uuid4().hex[:6]}",
                    now=t0 + timedelta(minutes=21),
                )
                sync_job_id = job.id

        try:
            ran = run_worker_once(
                SessionLocal,
                worker_id="worker-sync-1",
                workspace_id="demo-payment",
                scope_keys=("payment-reader", "default"),
                settings=settings,
                now_fn=lambda: t0 + timedelta(minutes=21),
                handler=lambda j: run_reliable_sync_job(
                    SessionLocal,
                    settings=settings,
                    workspace_id=j.workspace_id,
                    scope_keys=("payment-reader", "default"),
                    source_type=j.source_type or "github",
                    embedding_provider=emb,
                    existing_job_id=j.id,
                    now=t0 + timedelta(minutes=21),
                ),
            )
            assert ran is True
            with SessionLocal() as db:
                with db.begin():
                    set_rls_context(db, "demo-payment", ("default",))
                    finished = db.get(IndexJob, sync_job_id)
                    assert finished is not None
                    assert finished.status == "completed", finished.error_message
                    row = db.execute(
                        select(SyncStatus).where(
                            SyncStatus.workspace_id == "demo-payment",
                            SyncStatus.source_type == "github",
                        )
                    ).scalar_one()
                    assert row.last_error is None
                    assert row.last_success_at is not None
        finally:
            with SessionLocal() as db:
                with db.begin():
                    set_rls_context(db, "demo-payment", ("default",))
                    db.execute(delete(IndexJob).where(IndexJob.workspace_id == "demo-payment"))


def test_persistent_replay_activity_dedup_and_query_recovery():
    settings = _settings_with_teams()
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        SessionLocal = app.state.session_factory
        nonce = f"nonce-{uuid.uuid4().hex}"
        act_id = f"act-{uuid.uuid4().hex}"

        try:
            # 1. Persistent concurrent HMAC nonce replay protection
            with ThreadPoolExecutor(max_workers=2) as pool:
                n1, n2 = list(
                    pool.map(
                        lambda _: check_and_record_persistent_nonce(
                            SessionLocal,
                            nonce=nonce,
                            service_id="sarathi-teams-bot",
                            ttl_seconds=600,
                        ),
                        [1, 2],
                    )
                )
            assert sorted([n1, n2]) == [False, True]

            # 2. Persistent Teams activity deduplication via HTTP endpoint
            body_bytes = json.dumps(
                {
                    "question": "What is the current status of PAY-104?",
                    "workspace_id": "demo-payment",
                }
            ).encode("utf-8")
            ts = str(int(time.time()))
            http_nonce_1 = uuid.uuid4().hex
            sig_1 = compute_service_signature(
                secret="test-teams-secret-123456",
                method="POST",
                path="/api/v1/teams/query",
                query_string="",
                body_bytes=body_bytes,
                timestamp=ts,
                nonce=http_nonce_1,
                tenant_id="tenant-pilot",
                user_id="user-1",
                conversation_type="channel",
                conversation_id="conv-pilot-team",
            )
            resp1 = client.post(
                "/api/v1/teams/query",
                content=body_bytes,
                headers={
                    "Content-Type": "application/json",
                    "X-Sarathi-Service-Id": "sarathi-teams-bot",
                    "X-Sarathi-Timestamp": ts,
                    "X-Sarathi-Nonce": http_nonce_1,
                    "X-Sarathi-Signature": sig_1,
                    "X-Teams-Tenant-Id": "tenant-pilot",
                    "X-Teams-User-Id": "user-1",
                    "X-Teams-Conversation-Type": "channel",
                    "X-Teams-Conversation-Id": "conv-pilot-team",
                    "X-Teams-Activity-Id": act_id,
                },
            )
            assert resp1.status_code in (200, 202)

            http_nonce_2 = uuid.uuid4().hex
            sig_2 = compute_service_signature(
                secret="test-teams-secret-123456",
                method="POST",
                path="/api/v1/teams/query",
                query_string="",
                body_bytes=body_bytes,
                timestamp=ts,
                nonce=http_nonce_2,
                tenant_id="tenant-pilot",
                user_id="user-1",
                conversation_type="channel",
                conversation_id="conv-pilot-team",
            )
            resp2 = client.post(
                "/api/v1/teams/query",
                content=body_bytes,
                headers={
                    "Content-Type": "application/json",
                    "X-Sarathi-Service-Id": "sarathi-teams-bot",
                    "X-Sarathi-Timestamp": ts,
                    "X-Sarathi-Nonce": http_nonce_2,
                    "X-Sarathi-Signature": sig_2,
                    "X-Teams-Tenant-Id": "tenant-pilot",
                    "X-Teams-User-Id": "user-1",
                    "X-Teams-Conversation-Type": "channel",
                    "X-Teams-Conversation-Id": "conv-pilot-team",
                    "X-Teams-Activity-Id": act_id,
                },
            )
            assert resp2.status_code == 409

            # 3. Durable QueryJobManager recovery across restarts + RLS isolation
            with SessionLocal() as db:
                with db.begin():
                    ensure_demo_seed_data(db)
                    analyst = db.execute(
                        select(Principal).where(Principal.username == "demo-analyst")
                    ).scalar_one()
                    assert (
                        check_and_record_teams_activity(
                            db,
                            tenant_id="tenant-pilot",
                            conversation_id="conv-pilot-team",
                            activity_id=act_id,
                        )
                        is False
                    )

            mgr_before = QueryJobManager()
            qjob = mgr_before.create_job(
                analyst.id,
                "demo-payment",
                session_factory=SessionLocal,
                scope_keys=("default",),
                question="Why is PAY-104 blocked?",
            )
            qjob.llm_dispatched = True
            qjob.stage = "validating"
            mgr_before.persist_job_state(
                qjob, session_factory=SessionLocal, scope_keys=("default",)
            )

            # Simulate worker restart with a brand new QueryJobManager
            mgr_after = QueryJobManager()
            recovered = mgr_after.get_job(
                qjob.query_id,
                session_factory=SessionLocal,
                workspace_id="demo-payment",
                scope_keys=("default",),
            )
            assert recovered is not None
            assert recovered.llm_dispatched is True
            assert recovered.stage == "validating"

            # Cross-workspace RLS isolation on query_jobs
            isolated = mgr_after.get_job(
                qjob.query_id,
                session_factory=SessionLocal,
                workspace_id="demo-restricted",
                scope_keys=("restricted",),
            )
            assert isolated is None

            # Cross-principal poll ownership check via API
            other_tok = issue_demo_token(
                "demo-restricted", settings.demo_session_secret.get_secret_value()
            )
            poll_other = client.get(
                f"/api/v1/queries/{qjob.query_id}?workspace_id=demo-payment",
                headers={"Authorization": f"Bearer {other_tok}"},
            )
            assert poll_other.status_code == 403
        finally:
            with SessionLocal() as db:
                with db.begin():
                    db.execute(delete(ServiceNonceRecord).where(ServiceNonceRecord.nonce == nonce))
                    db.execute(
                        delete(TeamsActivityDedup).where(TeamsActivityDedup.activity_id == act_id)
                    )
                    set_rls_context(db, "demo-payment", ("default",))
                    db.execute(
                        delete(QueryJobRecord).where(QueryJobRecord.workspace_id == "demo-payment")
                    )


def test_worker_service_start_stop_and_automated_execution():
    settings = get_settings().model_copy(
        update={
            "sync_scheduler_enabled": True,
            "github_connector_mode": "fixture",
            "jira_connector_mode": "fixture",
            "teams_connector_mode": "fixture",
        }
    )
    app = create_app(settings)
    with TestClient(app):
        worker: DurableWorkerService = app.state.sync_worker
        assert worker.is_running is True
        SessionLocal = app.state.session_factory
        now = datetime(2026, 12, 16, 14, 0, 0, tzinfo=UTC)
        with SessionLocal() as db:
            with db.begin():
                ensure_demo_seed_data(db)
                set_rls_context(db, "demo-payment", ("default",))
                db.execute(delete(IndexJob).where(IndexJob.workspace_id == "demo-payment"))
                job, created = enqueue_sync_job(
                    db,
                    workspace_id="demo-payment",
                    source_type="github",
                    idempotency_key=f"worker-loop-{uuid.uuid4().hex[:6]}",
                    now=now,
                )
                assert created is True
                job_id = job.id
        try:
            processed = worker.tick(now=now + timedelta(seconds=1))
            assert processed >= 1
            with SessionLocal() as db:
                with db.begin():
                    set_rls_context(db, "demo-payment", ("default",))
                    done_job = db.get(IndexJob, job_id)
                    assert done_job is not None
                    assert done_job.status == "completed"
        finally:
            with SessionLocal() as db:
                with db.begin():
                    set_rls_context(db, "demo-payment", ("default",))
                    db.execute(delete(IndexJob).where(IndexJob.workspace_id == "demo-payment"))
    assert worker.is_running is False
