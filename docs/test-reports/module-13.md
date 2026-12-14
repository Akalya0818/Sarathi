# Module 13 Test Report — Microsoft Teams Bot Foundation

**Date:** 2026-12-09  
**Module:** 13 — Microsoft Teams Bot Foundation  
**Status:** `PASSED — AWAITING HUMAN APPROVAL`  
**Git Branch:** `feature/sarathi-teams-production` (checkpoint commit `a431e68`; `main` preserved at `370bffa`, zero remote pushes)

---

## 1. Environment, SDK & Tooling Summary

- **Python Environment:** `D:\sarathi-cache\envs\sarathi-teams` (`Python 3.12.16`, `245.34 MB` on `D:` drive). Existing `sarathi-rag` (`Python 3.11.18`) and `sarathi-db` preserved untouched.
- **Installed Teams SDK (`teams-bot/requirements.lock.txt`, 45 pinned packages):**
  - `microsoft-teams-apps==2.2.0`
  - `microsoft-teams-api==2.2.2`
  - `microsoft-teams-cards==2.2.2`
  - `microsoft-teams-common==2.2.2`
  - `fastapi==0.166.0`, `uvicorn==0.56.0`, `httpx==0.29.0`, `msal==1.39.0`, `pyjwt==2.15.1`, `pydantic-settings==2.16.4`
  - Zero `google-genai`, PyTorch, Ollama, or CUDA dependencies in `sarathi-teams`.
- **Node.js & Developer Tooling:** Existing Node.js `v22.16.0` satisfies `@microsoft/teams.cli` (`engines: >=22.12.0`). Installed `@microsoft/m365agentsplayground` and `@microsoft/teams.cli` isolated under `D:\sarathi-cache\npm-tools` (`81.35 MB`).

---

## 2. Implemented Teams Bot Service (`teams-bot/`)

- **Startup Command:** `.\scripts\start_teams_bot.ps1` (stop with `.\scripts\stop_teams_bot.ps1`), bound strictly to `http://127.0.0.1:3978`.
- **Endpoints (`teams-bot/app/main.py`):**
  - `POST /api/messages` (real `microsoft-teams-apps` `FastAPIAdapter` + `App`)
  - `GET /health/live`
  - `GET /health/ready` (reports `mode`, `auth_enforced`, `sdk_version`, `rag_integration_enabled=false`, zero secret exposure)
- **Mention, Scope, HTML & Deduplication (`activity_validation.py`, `activity_deduplication.py`, `messages.py`):**
  - Supports `personal`, `channel`/`team`, and `groupChat`.
  - Shared scopes require a structured `MentionEntity` targeting the bot (plain-text `@Sarathi` without `MentionEntity` is ignored).
  - Uses SDK `strip_mentions_text(..., StripMentionsTextOptions(account_id=bot_mention_id))` to strip **only** the bot's mention while preserving other users' `@mentions` (e.g. `@Priya`, `@Aarav`).
  - Handles HTML formatting, empty questions, oversized messages (`> 2000` chars), bot-to-bot loops, unsupported scopes (`broadcast`), and bounded in-memory `(tenant_id, conversation_id, activity_id)` deduplication.
- **Security Controls (`config.py`):**
  - Fail-closed defaults (`TEAMS_APP_MODE=production`, `TEAMS_ALLOW_UNAUTHENTICATED_PLAYGROUND=false`).
  - Refuses startup if unauthenticated Playground mode is combined with `production` mode or any non-loopback host (`0.0.0.0`).
  - Rejects unauthenticated `POST /api/messages` with `401` in `production` mode.

---

## 3. Microsoft 365 Agents Playground Verification

- Started `teams-bot` on `http://127.0.0.1:3978` (`local_playground` mode) and `@microsoft/m365agentsplayground` on `http://127.0.0.1:56150`.
- Sent `"What is the status of PAY-104?"` through the Playground browser UI -> received real SDK echo reply:
  > `I received your question: What is the status of PAY-104?`  
  > `Sarathi Teams bot is running. RAG integration is not enabled yet.`
- **Measured Playground End-to-End Latency:** `608 ms`.
- **Screenshot:** `docs/test-reports/screenshots/08-teams-playground.png`.

---

## 4. Mandatory Test & Regression Results

| Suite | Command | Result |
|---|---|---|
| Teams Bot Lint | `ruff check .` (`teams-bot/`) | `All checks passed!` |
| Teams Bot Unit & SDK Integration | `pytest -v` (`teams-bot/tests/test_teams_bot.py`) | **`6 passed, 5 warnings in 5.54s`** (1 upstream `ExperimentalWarning: HtmlWidgetSecurityPolicy` + 4 upstream `DeprecationWarning: The bot client is deprecated` from `microsoft-teams-api`) |
| RAG Backend Lint & Regression | `ruff check . && pytest -q` (`backend/`) | `All checks passed!`, **`41 passed, 1 warning in 41.88s`** |
| Frontend Lint, Typecheck, Vitest, Build | `npm run lint && npm run typecheck && npm run test && npm run build` (`frontend/`) | **`3/3` Vitest passed, built in `16.05s`, exit `0`** |

### Acceptance-Criteria Mapping (`tests/test_teams_bot.py`)
- Python 3.12+, `microsoft-teams-apps==2.2.0`, zero `google-genai`: `test_python312_sdk_and_zero_gemini_dependency` (PASSED)
- Fail-closed production auth & loopback-only Playground restriction: `test_fail_closed_security_configuration` (PASSED)
- `/health/live`, `/health/ready`, no secret leak, `401` in production mode: `test_health_endpoints_and_production_auth_rejection` (PASSED)
- Real SDK `/api/messages` malformed & `typing` activity handling: `test_playground_sdk_message_endpoint_and_malformed_activity` (PASSED)
- `personal`, `channel`, `groupChat`, plain-text `@Sarathi` rejection, other-user mention preservation, multiple mentions, HTML, empty, oversized, bot loop, unsupported scope: `test_mention_scopes_html_multiple_mentions_and_bot_loop` (PASSED)
- Echo format, duplicate activity suppression, reply exception safety: `test_handler_echo_deduplication_and_reply_exception_safety` (PASSED)

---

## 5. Remaining Limitations & Next Steps

- Activity deduplication is single-instance in-memory (`OrderedDict`); persistent multi-instance deduplication is deferred to Module 19.
- RAG backend integration (`/api/v1/teams/query`) is intentionally not enabled until Module 14.
- **Next Module (Not Started):** Module 14 — Existing RAG backend integration (requires `GREEN SIGNAL MODULE 13`).
