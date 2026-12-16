# Module 18A Test Report — Live Jira Cloud Synthetic Pilot Integration

**Status:** `APPROVED` (`GREEN SIGNAL MODULE 18A`, 2026-12-16)  
**Branch:** `feature/sarathi-teams-production`  
**Date:** 2026-12-16  

---

## 1. Verified Jira Cloud Target & Authentication

- **Site:** `https://nithesraa006-1796886487744.atlassian.net`
- **Cloud ID:** `62302185-8101-4933-9e34-3fd064c50c1c`
- **Project / Board:** `PAY` (`Sarathi Payment Engineering`, Kanban Board `3`, Free Plan)
- **Authentication Mode:** `scoped_gateway` (`https://api.atlassian.com/ex/jira/62302185-8101-4933-9e34-3fd064c50c1c/rest/api/3`, HTTP Basic Auth with `JIRA_READ_TOKEN` scoped to `read:jira-work` for runtime sync; `JIRA_SEED_TOKEN` used only during approved seeding & reversible transition test).
- **Verified Endpoints:** `GET /project/PAY` (`200`), `GET /project/PAY/statuses` (`200`), `GET /priority` (`200`), `GET /issueLinkType` (`200`), `GET /search/jql` (`200`, `nextPageToken` pagination), `GET /issue/{key}/comment`, `GET /issue/{key}/changelog`, `POST /issue/{key}/transitions`, `POST /issueLink`.

---

## 2. Synthetic Seeding & Fixture-to-Live Mapping

- **Seeding Script:** `scripts/seed_jira_synthetic.py`
- **Durable Mapping:** `fixtures/jira/demo-payment/live_issue_mapping.json`
- **Seeded Items:** `9` synthetic `Task` issues (`PAY-104`..`PAY-112` → `PAY-1`..`PAY-9`), `2` comments (`PAY-1`, `PAY-3`), `2` `Blocks` links (`PAY-3` blocks `PAY-1`, `PAY-1` blocks `PAY-2`).
- **Idempotency Check:** Re-running `--dry-run` returned `existing_issue_count: 9` and `action: skip_existing` for all `9` issues and both `Blocks` links.

---

## 3. Live Synchronization, Reversible `PAY-1` Transition & RAG Integration

1. **Initial Live Sync (`PAY-1`..`PAY-9` into `demo-payment`):**
   - `total_records=9`, `is_synthetic=True`, `sync_ms=12447.1`, `rag_ms=365.3`
   - `total_chunks_considered=44`, `episodes=9`, `total_embeddings=44` (GitHub & Teams synthetic fixtures preserved).
   - Exact SQL lookup: `PAY-1` → `[('PAY-1', 'In Progress', 'High')]`; `PAY-104` alias → `[('PAY-1', 'In Progress')]`.
2. **Reversible `PAY-1` Status Transition (`In Progress -> In Review`):**
   - Incremental sync (`updated >= "-30m"`): `total=9`, `new_rev=1`, `tombstoned=0`, `sync_ms=2072.9`, `rag_ms=1373.0`.
   - Exact SQL `PAY-104` alias after transition: `[('PAY-1', 'In Review')]`; obsolete chunk invalidation: `inactive_jira_chunks=27`.
3. **Restoration (`In Review -> In Progress`):**
   - Incremental sync (`updated >= "-30m"`): `total=9`, `new_rev=1`, `sync_ms=1799.4`, `rag_ms=764.9`.
   - Exact SQL `PAY-1` restored: `[('PAY-1', 'In Progress')]`; `PAY-104` alias restored: `[('PAY-1', 'In Progress')]`; `total_embeddings=44`.

---

## 4. Live E2E Demonstration (React & Microsoft 365 Agents Playground)

- **React Exact SQL Lookup (`What is the current status of PAY-1?`, 0 Gemini calls):** `answered` (`Exact SQL Lookup (LLM bypassed)`), `0.04 s`, citing `[E1] Jira PAY-1: Integrate Merchant Payment Gateway v2` (`docs/test-reports/screenshots/11-jira-live-react-grounded.png`).
- **Playground Exact SQL Alias (`What is the current status of PAY-104?`, 0 Gemini calls):** Adaptive Card resolved `PAY-104 -> PAY-1` (`In Progress`, `Aarav Mehta`, `High`, `[E1] Jira: PAY-1`).
- **Playground Cross-Source (`Why is PAY-104's Friday release at risk even though Jira says In Progress?`):** Adaptive Card (`latency_ms=5455.98`, `201 Created`) citing `[E1] Github: Payment Gateway v2 Release Plan (PAY-104)` and `[E3] Teams: Teams #payment-release-standup (conv-pay-release)` (`docs/test-reports/screenshots/12-jira-live-playground-cross-source.png`).
- **Total Gemini Calls in Batch:** `<= 3` approved synthetic calls (exact SQL lookups used `0` Gemini calls).

---

## 5. Resource Measurements (5-Process Live Stack)

- **System RAM:** `755.6 MB` free / `7876.7 MB` total
- **Teams Bot (`:3978`):** `WS = 49.6 MB`, `PeakWS = 93.3 MB`
- **Vite Frontend (`:5173`):** `WS = 29.8 MB`, `PeakWS = 127.3 MB`
- **PostgreSQL (`:5432`):** `WS = 7.1 MB`, `PeakWS = 21.2 MB`
- **FastAPI Backend (`:8000`):** `WS = 215.5 MB`, `PeakWS = 456.2 MB`
- **Agents Playground (`:56150`):** `WS = 71.3 MB`, `PeakWS = 110.5 MB`

---

## 6. Security & Regression Test Summary

| Suite | Command | Result |
|---|---|---|
| `backend` (includes `test_jira_live_synthetic.py`) | `ruff check . && pytest -q` | `All checks passed!`, **`46 passed, 1 warning in 70.64s`** |
| `teams-bot` | `ruff check . && pytest -v` | `All checks passed!`, **`13 passed, 7 warnings in 5.33s`** |
| `frontend` | `npm run lint && npm run typecheck && npx vitest run tests --pool=forks --poolOptions.forks.singleFork && npm run build` | **`3 passed in 3.63s`**, `vite build` `✓ built in 15.11s` |

- **Synthetic Provenance Quarantine:** Verified `verify_live_issue_synthetic_provenance` and `validate_synthetic_provenance_for_gemini` reject unverified/modified comments or tampered hashes with `ProvenanceGuardError` (`0` external LLM calls).
- **RLS & Project Isolation:** Verified `demo-restricted` sees `0` `PAY` records and unauthorized project/JQL scopes raise `ConnectorError`.

---

## 7. Required Manual Action & Remaining Limitations

- **Temporary Seed Token Retired:** `JIRA_SEED_TOKEN` has been removed from `.env` (`False`) and `PAY-1` remains `In Progress` (`200 OK`). `JIRA_READ_TOKEN` is used exclusively for read-only sync.
- **Final Acceptance Verification (2026-12-16):**
  - Cross-source packet (`Why is PAY-104's Friday release at risk even though Jira says In Progress?`) verified to contain `E1` (`github`), `E2` (`jira` `PAY-1: Integrate Merchant Payment Gateway v2`), `E3` (`teams`), `E4` (`github`), and `E5` (`jira` `PAY-2`).
  - Stale evidence packet invalidation (`recheck_packet_freshness_and_auth`) verified: `True` before revision edit → `False` after `current_revision_id` change.
  - Insufficient-evidence abstention verified: `status='insufficient_evidence'`, `claims=[]`, `limitations=[...]`.
  - Exact Gemini call count from `task-1998.log`: **`3`** (`f2092a3d...`, `924151ea...`, `5c69c29b...`); exact SQL lookups (`1a69792d...`, `9c0d5b82...`, `89603a38...`) used `0` Gemini calls.
- **Remaining Limitations:** Modules 15 and 16 remain on hold pending PearlThoughts Entra ID `Application Developer` permission; `JIRA_CONNECTOR_MODE=fixture` remains the default in `.env.example` until `live_synthetic` is explicitly enabled.
