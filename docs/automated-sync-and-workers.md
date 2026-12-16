# Sarathi Automated Synchronization & Durable Worker Guide

## 1. Architecture Overview
Sarathi uses PostgreSQL (`index_jobs`, `sync_status`, `query_jobs`, `service_nonces`, `teams_activity_dedup`) rather than Redis, Celery, or Kafka to keep memory footprint suitable for 8 GB RAM hardware.

## 2. Durable Job Queue (`backend/app/jobs/queue.py`)
- **Atomic Claiming:** `claim_next_job` uses `SELECT ... FOR UPDATE SKIP LOCKED` scoped under PostgreSQL RLS (`app.workspace_id` + `app.scope_keys`).
- **Leases & Fencing:** Workers claim jobs with `lease_owner` and `lease_expires_at`, renew via `renew_job_lease`, and finalize via `complete_job` / `fail_or_retry_job` fenced on `(lease_owner, attempt_count)`. Stale workers cannot overwrite results after lease expiration.
- **No Long DB Locks:** `run_worker_once` claims in a short transaction, runs `handler` outside any DB transaction, and finalizes in a second short transaction.
- **Retries & Cancellation:** Bounded exponential backoff with jitter (`compute_backoff_seconds`), `max_attempts`, terminal `failed` state, and cooperative `request_job_cancellation`.

## 3. Sync Scheduler Defaults (`.env.example`)
Automatic external synchronization is **disabled by default** (`SYNC_SCHEDULER_ENABLED=false`):
- `SYNC_GITHUB_ENABLED=true`, `SYNC_GITHUB_INTERVAL_SECONDS=900` (15 minutes)
- `SYNC_JIRA_ENABLED=true`, `SYNC_JIRA_INTERVAL_SECONDS=300` (5 minutes)
- `SYNC_TEAMS_ENABLED=false`, `SYNC_TEAMS_INTERVAL_SECONDS=900` (15 minutes, disabled until live access is authorized)

## 4. Checkpoint Safety & Reliable Indexing (`backend/app/jobs/sync_runner.py`)
`run_reliable_sync_job` snapshots `SyncStatus.last_success_at` and `SyncStatus.cursor` before running ingestion, chunking, incremental embedding/FTS indexing, and episode rebuild. If any stage fails, `last_success_at` and `cursor` are restored and `last_error` is recorded.

## 5. Persistent Security & Query Recovery
- **HMAC Replay Protection (`service_nonces`):** `check_and_record_persistent_nonce` atomically inserts nonces with `ON CONFLICT DO NOTHING` and purges expired entries.
- **Teams Activity Deduplication (`teams_activity_dedup`):** `check_and_record_teams_activity` atomically deduplicates `(tenant_id, conversation_id, activity_id)` across restarts.
- **Durable Query Jobs (`query_jobs`):** `QueryJobManager` persists `stage`, `llm_dispatched`, and `response_payload` under RLS so worker restarts can recover state without re-dispatching unknown LLM calls.
