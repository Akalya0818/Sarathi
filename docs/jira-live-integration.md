# Sarathi — Live Jira Cloud Synthetic Pilot Integration (Module 18A)

**Target Site:** `https://nithesraa006-1796886487744.atlassian.net`  
**Cloud ID:** `62302185-8101-4933-9e34-3fd064c50c1c`  
**Project / Board:** `PAY` (`Sarathi Payment Engineering`, Kanban Board `3`, Free Plan)  
**Default Mode:** `JIRA_CONNECTOR_MODE=fixture` (safe default; `live_synthetic` opt-in)

---

## 1. Architecture & Components

- **Configuration ([backend/app/config.py](../backend/app/config.py)):**
  - `JIRA_CONNECTOR_MODE`: `fixture` (default) or `live_synthetic`
  - `JIRA_AUTH_MODE`: `scoped_gateway` (`https://api.atlassian.com/ex/jira/{cloudId}/rest/api/3`) or `direct_basic`
  - `JIRA_PROJECT_KEY=PAY`, `JIRA_BOARD_ID=3`, `JIRA_READ_TOKEN` (backend runtime only; `JIRA_SEED_TOKEN` is temporary and never used by the backend runtime).
- **Idempotent Seeding & Mapping ([scripts/seed_jira_synthetic.py](../scripts/seed_jira_synthetic.py), [fixtures/jira/demo-payment/live_issue_mapping.json](../fixtures/jira/demo-payment/live_issue_mapping.json)):**
  - Seeds the 9 synthetic `PAY` issues (`PAY-104`..`PAY-112` → `PAY-1`..`PAY-9`), 2 comments, and 2 `Blocks` links (`PAY-3` blocks `PAY-1`, `PAY-1` blocks `PAY-2`) with deterministic `sarathi-synthetic` and `sarathi-fixture-<KEY>` labels.
  - Preserves imported historical changelog context and synthetic assignees without fabricating Jira user accounts or historical Jira timestamps.
- **Live Connector ([backend/app/connectors/jira.py](../backend/app/connectors/jira.py)):**
  - Queries `GET /rest/api/3/search/jql` with `nextPageToken` pagination, project-scoped JQL (`project = PAY`), incremental `updated >=` watermark support, paginated `/comment` and `/changelog`, ADF-to-text parsing, `429 Retry-After` + transient `5xx` retry, and real `https://.../browse/PAY-*` citation URLs.
  - Incomplete or failed scans raise `ConnectorError` and never tombstone existing records.
- **Alias Resolution & RAG Integration ([backend/app/connectors/jira_mapping.py](../backend/app/connectors/jira_mapping.py), [backend/app/retrieval/pipeline.py](../backend/app/retrieval/pipeline.py), [backend/app/delivery/linking.py](../backend/app/delivery/linking.py)):**
  - `expand_jira_key_aliases` resolves `PAY-104 <-> PAY-1` in exact Jira SQL lookup, entity linking, and Teams service queries so GitHub/Teams references to `PAY-104` connect to live `PAY-1` without duplicating fixture + live records.
- **Strict Synthetic Provenance Quarantine ([backend/app/connectors/jira_mapping.py](../backend/app/connectors/jira_mapping.py), [backend/app/generation/provenance_guard.py](../backend/app/generation/provenance_guard.py)):**
  - `verify_live_issue_synthetic_provenance` never trusts labels alone: it verifies `live_key`, `live_id`, `[sarathi-comment:...]` markers, and approved content hashes. Any unverified or manually modified issue/comment is marked `is_synthetic=False` (`quarantined_*`) and blocked from Gemini free-tier calls with `0` outbound LLM requests.
