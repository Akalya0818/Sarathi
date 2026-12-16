# Module 18C Test Report — Microsoft Teams Data Connector (Microsoft Graph v1.0)

**Status:** `IMPLEMENTED AND MOCK-VERIFIED — LIVE VERIFICATION PENDING`  
**Branch:** `feature/sarathi-teams-production`  
**Date:** 2026-12-16  

---

## 1. Implementation Summary

- **Configuration (`backend/app/config.py`, `.env.example`):** Added `TEAMS_CONNECTOR_MODE=fixture|live` (`fixture` default), `TEAMS_GRAPH_BASE_URL`, `TEAMS_GRAPH_TENANT_ID`, `TEAMS_GRAPH_CLIENT_ID`, `TEAMS_GRAPH_CLIENT_SECRET`, `TEAMS_GRAPH_ALLOWED_TEAM_IDS`, and `TEAMS_GRAPH_ALLOWED_CHANNEL_IDS`.
- **Microsoft Graph v1.0 Connector (`backend/app/connectors/teams.py`):**
  - Injectable `GraphTokenProvider` (`StaticTokenProvider`, `ClientCredentialsTokenProvider`).
  - Channel messages (`GET /teams/{team-id}/channels/{channel-id}/messages?$top=50`) and threaded replies (`GET .../messages/{message-id}/replies?$top=50`) with `@odata.nextLink` pagination.
  - Strict `@odata.nextLink` validation (`_validate_odata_next_link`: HTTPS-only, exact `graph.microsoft.com` host & path prefix) preventing Bearer token leakage.
  - Fail-closed `tenant_id`, `team_id`, and `channel_id` allowlists.
  - Complete paginated scan reconciliation (`authoritative_snapshot=True` only when all root & reply pages succeed; incomplete/failed scans raise `ConnectorError` without advancing `SyncStatus` or deleting records).
  - Preserves `replyToId`, `lastEditedDateTime` (`[edited]`), `deletedDateTime` (`[Message deleted]`), HTML-to-text normalization (`clean_teams_html`), and Teams `webUrl` citations.
  - Marks all live/mocked Graph records `is_synthetic=False` (`provenance_status="live_graph_unverified"`), ensuring Gemini free-tier calls are blocked (`0` external LLM calls).
- **Ingestion Dispatch & Documentation:** Added `build_live_teams_graph_scope` in `backend/app/connectors/ingestion.py`, wired `routes.py`, and authored `docs/teams-graph-authentication-guide.md` (`ChannelMessage.Read.Group` RSC).

---

## 2. Deterministic & Regression Test Results

| Suite | Command | Result |
|---|---|---|
| `backend` (includes `test_teams_graph_connector.py`) | `ruff check . && pytest -q` | `All checks passed!`, **`51 passed, 1 warning in 102.77s`** |
| `teams-bot` | `ruff check . && pytest -v` | `All checks passed!`, **`13 passed, 7 warnings in 5.17s`** |
| `frontend` | `npm run lint && npm run typecheck && npx vitest run tests --pool=forks --poolOptions.forks.singleFork && npm run build` | **`3 passed in 4.59s`**, `vite build` `✓ built in 3.68s` |

- **Module 18C Mock-Verified Coverage (`backend/tests/test_teams_graph_connector.py`):**
  - Root + reply pagination across `@odata.nextLink`, `429 Retry-After`, edited & deleted message masking, HTML cleaning, and `webUrl` citations.
  - Malicious `@odata.nextLink` rejection (`evil.example.com`, `http://`, `/v1.0/users`).
  - Unauthorized `tenant_id`, `team_id`, and `channel_id` rejection.
  - HTTP `401`/`403`/`503` failed-scan preservation of existing `demo-payment` Teams fixtures.
  - `demo-restricted` RLS isolation, stale `EvidencePacket` invalidation (`recheck_packet_freshness_and_auth` -> `False`), and `ProvenanceGuardError` (`0` Gemini calls on Graph records).

---

## 3. Remaining External Dependencies

- Live company Microsoft Entra registration, `ChannelMessage.Read.Group` RSC consent, and designated PearlThoughts test team/channel IDs remain pending management/IT approval (Modules 15–16).
