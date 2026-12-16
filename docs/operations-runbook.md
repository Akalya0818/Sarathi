# Sarathi Operations Runbook

## 1. Start, Stop & Health Checks
- **Start local demo:** `.\scripts\start_local.ps1` (or `.\scripts\demo_start.ps1`)
- **Stop local demo:** `.\scripts\stop_local.ps1`
- **Start/Stop Teams pilot:** `.\scripts\start_teams_pilot.ps1` / `.\scripts\stop_teams_pilot.ps1`
- **Liveness / Readiness:** `GET http://127.0.0.1:8000/health/live` and `GET http://127.0.0.1:8000/health/ready`
- **Workspace Ops Summary:** `GET /api/v1/ops/summary?workspace_id=<id>` (returns `queue_depth`, `failed_jobs`, `auth_denials`, `sync_freshness`, `worker_running`).

## 2. Synchronization & Failed Jobs
- **Manual sync:** Use `POST /api/v1/ingestions` (or the Data Sources refresh button in React).
- **Scheduled sync:** Disabled by default (`SYNC_SCHEDULER_ENABLED=false`). Set `SYNC_SCHEDULER_ENABLED=true` only after live credentials and permissions are verified.
- **Failed jobs:** Check `index_jobs` (`status='failed'`) and `sync_status.last_error`; `SyncStatus.last_success_at` and `cursor` are preserved on failure so re-enqueuing safely reprocesses incomplete work.

## 3. Security & Credential Operations
- **Revoke employee access:** Set `principals.is_disabled = true` or `entra_identity_mappings.is_disabled = true` and/or set `access_scopes.revoked_at = now()`.
- **Rotate API credentials:** Update `GITHUB_READ_TOKEN`, `JIRA_READ_TOKEN`, `TEAMS_SERVICE_SECRET`, or Entra client secret in secret store and restart services.
- **LLM failures / quota:** Backend returns structured `provider_unavailable` / `quota_exhausted` responses; `query_jobs.llm_dispatched` prevents duplicate generation on unknown completion.
