# Module 15 Test Report — Microsoft Teams Registration & Packaging

**Status:** `BLOCKED — ADMIN APPROVAL REQUIRED`  
**Branch:** `feature/sarathi-teams-production`  
**Date:** 2026-12-10  

---

## 1. Registration Blocker (Exact Observed Output)

After verifying `teams status` (`Nithes@pearlthoughts.com`, `Sideloading: enabled`) and `teams app list --json` (`[]`), executing the authorized registration command:

```powershell
teams app create --teams-managed --sign-in-audience myOrg --name Sarathi --env d:\Pearl_Thoughts\sarathi-rag-demo\teams-bot\.env.teams --color-icon d:\Pearl_Thoughts\sarathi-rag-demo\teams-app\color.png --outline-icon d:\Pearl_Thoughts\sarathi-rag-demo\teams-app\outline.png --json
```

returned **`exit_code=1`**:
```json
{
  "ok": false,
  "error": {
    "code": "UNKNOWN",
    "message": "Failed to create AAD app: 403 {\"errorMessage\":\"The dependent service could not complete the request.\",\"errorCode\":\"Forbidden\"}"
  }
}
```
Subsequent `teams app list --json` confirmed `[]` (no partial or duplicate app created).

**Root Cause:** The PearlThoughts Microsoft Entra ID tenant restricts non-administrator users (`Nithes@pearlthoughts.com`) from creating Microsoft Entra ID App Registrations (`AAD app: 403 Forbidden`). Because even `--teams-managed` registration creates an Entra ID application identity, an **IT / Microsoft Entra Administrator** must either:
1. Temporarily assign `Application Developer` to `Nithes@pearlthoughts.com` (or allow app registrations), **OR**
2. Create the single-tenant (`myOrg`) Entra App Registration + Teams-managed Bot on your behalf (with zero broad Microsoft Graph permissions) and share the `Application (client) ID`, `Directory (tenant) ID`, and `Client Secret` securely out-of-band (never in chat/Git).

Additionally, `devtunnel.exe user show` (`C:\Users\ADMIN\AppData\Local\Microsoft\WinGet\Packages\Microsoft.devtunnel_Microsoft.Winget.Source_8wekyb3d8bbwe\devtunnel.exe`) was verified on 2026-12-10 and returned:
```text
Logged in as Nithes@pearlthoughts.com using Microsoft.
```
No tunnel has been created or started while Entra app registration remains blocked.

---

## 2. Completed & Verified Module 15 Work

1. **Tooling & URL Verification:**
   - `@microsoft/teams.cli` `3.1.0` verified at `D:\sarathi-cache\npm-tools\node_modules\.bin\teams.cmd`.
   - `Microsoft.devtunnel` `1.0.2214+1f0bfebb14` installed via `winget`.
   - Company URLs checked: `https://pearlthoughts.com/` (`200`), `https://pearlthoughts.com/privacy/` (`200`), `https://pearlthoughts.com/terms` (`308 Permanent Redirect`). Applicability to Sarathi remains pending company confirmation.
2. **Production Bot Authentication & Ingress Hardening (`teams-bot/`):**
   - `teams-bot/app/main.py`: disables `/docs`, `/redoc`, and `/openapi.json` (`404`) when `TEAMS_APP_MODE=production`.
   - `teams-bot/app/config.py`, `teams-bot/app/security/activity_validation.py`, `teams-bot/app/handlers/messages.py`: enforces fail-closed `tenant_id` allowlist (`is_authorized_tenant`) and HTTPS Microsoft `serviceUrl` validation (`is_trusted_service_url`).
   - `teams-bot/.env.example`: documented production registration & pilot variables.
3. **Manifest, Icons & Scripts Prepared:**
   - `teams-app/color.png` (`192x192` RGBA PNG, `1038` bytes) and `teams-app/outline.png` (`32x32` RGBA PNG, `170` bytes).
   - `teams-app/manifest.json` (`v1.19` template with `personal`, `team`, `groupChat` scopes and explicit `PENDING_` placeholders — `sarathi-teams-app.zip` intentionally not generated until registration IDs and tunnel domain are populated).
   - `scripts/package_teams_app.ps1`, `scripts/start_teams_pilot.ps1`, `scripts/stop_teams_pilot.ps1`.
   - Documentation updated: `docs/teams-app-registration.md`, `docs/teams-installation-guide.md`, `docs/teams-permission-checklist.md`.

---

## 3. Executed Module 15 Security & Unit Tests

- `teams-bot`: `ruff check .` -> `All checks passed!`; `pytest -v` -> **`13 passed, 7 warnings in 3.76s`** (`tests/test_teams_production_auth.py` + `tests/test_teams_bot.py` + `tests/test_rag_integration.py`).
  - Verified `/docs` & `/openapi.json` return `404` in `production` mode.
  - Verified `TEAMS_ALLOW_UNAUTHENTICATED_PLAYGROUND=true` raises `ValidationError` in `production` mode.
  - Verified missing, forged, wrong-audience, and expired Bearer JWTs return `401 Unauthorized` on `POST /api/messages`.
  - Verified unauthorized `tenant_id` and untrusted/non-HTTPS `serviceUrl` are rejected before calling the RAG backend.
  - Verified `color.png` (`192x192` RGBA) and `outline.png` (`32x32` RGBA) dimensions and `manifest.json` structure.

---

## 4. Next Steps to Unblock Module 15

1. Obtain IT/Entra Admin approval for single-tenant (`myOrg`) Entra App Registration (or out-of-band `TEAMS_BOT_ID`, `TEAMS_BOT_SECRET`, `TEAMS_TENANT_ID`).
2. Resume Module 15 to create the port `3978` HTTPS tunnel using `C:\Users\ADMIN\AppData\Local\Microsoft\WinGet\Packages\Microsoft.devtunnel_Microsoft.Winget.Source_8wekyb3d8bbwe\devtunnel.exe`, complete registration, build & validate `teams-app/sarathi-teams-app.zip`, test live tunnel ingress (`401` on unauthenticated `POST /api/messages`, `404` on `/docs`), and run full regression suites before `GREEN SIGNAL MODULE 15`.
