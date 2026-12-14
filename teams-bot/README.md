# Sarathi Teams Bot Service

Isolated Microsoft Teams bot service (`microsoft-teams-apps==2.2.0`) running on `127.0.0.1:3978` in Python 3.12 (`D:\sarathi-cache\envs\sarathi-teams`).

## Local Development (Agents Playground + RAG Backend)

Set in `teams-bot/.env` for local Playground testing only:
```env
TEAMS_APP_MODE=local_playground
TEAMS_ALLOW_UNAUTHENTICATED_PLAYGROUND=true
RAG_BACKEND_URL=http://127.0.0.1:8000
TEAMS_SERVICE_ID=sarathi-teams-bot
TEAMS_SERVICE_SECRET=<shared-hmac-secret-matching-backend>
RAG_INTEGRATION_ENABLED=true
```
Start the RAG backend (`127.0.0.1:8000`) and PostgreSQL (`127.0.0.1:5432`), then start the Teams bot:
```powershell
cd D:\Pearl_Thoughts\sarathi-rag-demo
.\scripts\start_teams_bot.ps1
```
Start Microsoft 365 Agents Playground in a second terminal:
```powershell
& "D:\sarathi-cache\npm-tools\node_modules\.bin\agentsplayground.cmd" -e "http://127.0.0.1:3978/api/messages" -c msteams -p 56150
```

## Architecture & Security Controls (Module 14)
- **Signed Service-to-Service Auth:** Calls `POST /api/v1/teams/query` and `GET /api/v1/teams/queries/{query_id}` on `127.0.0.1:8000` with `X-Sarathi-Service-Id`, `X-Sarathi-Timestamp`, `X-Sarathi-Nonce`, `X-Sarathi-Signature` (HMAC-SHA256 bound to method, path, body SHA-256, and verified Teams identity).
- **Synthetic Pilot Allowlist:** Backend maps only allowlisted `TEAMS_PILOT_USER_IDS` and `TEAMS_PILOT_SHARED_CONVERSATIONS` to `demo-payment` and enforces the approved synthetic-question policy.
- **Adaptive Cards:** Formats grounded answers (`Recorded Facts`, `Reported Statements`, `Inferred Risks`, `Proposed Actions`, `Limitations`, `Sources & Citations`) with `127.0.0.1`/`localhost` URLs redacted and zero confidence percentages.

## Endpoints
- `POST /api/messages` — Microsoft Teams Bot Framework activity endpoint
- `GET /health/live` — Liveness probe
- `GET /health/ready` — Readiness probe (reports mode, auth enforcement, SDK version, RAG integration status)
