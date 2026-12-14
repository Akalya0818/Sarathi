# Sarathi — Microsoft Teams App Registration & Dev Tunnel Guide

**Status:** Module 15 Preparation (Pending company authorization for bot registration, HTTPS tunnel exposure, and manifest policy URLs)  
**Tenant:** PearlThoughts (`Nithes@pearlthoughts.com`, `Sideloading: enabled`, `Azure CLI: not installed`)  
**Registration Strategy:** Teams-managed bot registration (`--teams-managed`, `--sign-in-audience myOrg`) — zero paid Azure resources, no broad Microsoft Graph permissions.

---

## 1. Prerequisites Verified

- **Teams Developer CLI:** `@microsoft/teams.cli` `3.1.0` (`D:\sarathi-cache\npm-tools\node_modules\.bin\teams.cmd`)
- **Microsoft Dev Tunnels:** `1.0.2214+1f0bfebb14` (`devtunnel.exe` installed via `winget`)
- **Duplicate Check:** `teams app list` returned `No apps found.`

---

## 2. Secure HTTPS Dev Tunnel Procedure (Execute Only After Company Authorization)

Only port `3978` (`teams-bot` in authenticated `production` mode) may be exposed via HTTPS. Ports `8000` (FastAPI), `5432` (PostgreSQL), and `5173` (React) must remain strictly bound to `127.0.0.1`.

1. Authenticate `devtunnel` with your organizational account:
   ```powershell
   devtunnel user login
   ```
2. Create and host a dedicated tunnel for port `3978`:
   ```powershell
   devtunnel create sarathi-teams-pilot --allow-anonymous
   devtunnel port create sarathi-teams-pilot -p 3978 --protocol https
   devtunnel host sarathi-teams-pilot
   ```
   > **Note:** `--allow-anonymous` on the Dev Tunnel relay allows Microsoft Bot Framework's cloud service to reach `/api/messages`, while `teams-bot` (`TEAMS_APP_MODE=production`, `TEAMS_ALLOW_UNAUTHENTICATED_PLAYGROUND=false`) still enforces Microsoft JWT authentication, `tenant_id` pinning, and HTTPS `serviceUrl` validation, and disables `/docs` and `/openapi.json`.
3. To stop or delete the tunnel when testing ends:
   - Press `Ctrl+C` in the `devtunnel host` terminal, or run `devtunnel delete sarathi-teams-pilot`.

---

## 3. Teams-Managed Bot Registration (Execute Only After Company Authorization)

1. Register Sarathi (single-org, Teams-managed) using the HTTPS tunnel URL:
   ```powershell
   $teams = "D:\sarathi-cache\npm-tools\node_modules\.bin\teams.cmd"
   & $teams app create --teams-managed --sign-in-audience myOrg --name Sarathi --endpoint "https://<tunnel-host>-3978.inc1.devtunnels.ms/api/messages" --env "d:\Pearl_Thoughts\sarathi-rag-demo\teams-bot\.env.teams" --color-icon "d:\Pearl_Thoughts\sarathi-rag-demo\teams-app\color.png" --outline-icon "d:\Pearl_Thoughts\sarathi-rag-demo\teams-app\outline.png"
   ```
2. Move the generated `TEAMS_BOT_ID` / `TEAMS_BOT_SECRET` / `TEAMS_TENANT_ID` into `teams-bot/.env` (never commit `.env` or `.env.teams` to Git) with:
   - `TEAMS_APP_MODE=production`
   - `TEAMS_ALLOW_UNAUTHENTICATED_PLAYGROUND=false`
3. Update `teams-app/manifest.json` with the registered `id`, `botId`, `validDomains`, and official PearlThoughts HTTPS `websiteUrl`, `privacyUrl`, and `termsOfUseUrl`.
4. Package and validate `teams-app/sarathi-teams-app.zip`:
   ```powershell
   .\scripts\package_teams_app.ps1
   ```

---

## 4. Non-Secret Registered Identifiers (To Be Recorded After Registration)

- **Teams App ID:** `PENDING_COMPANY_AUTHORIZATION`
- **Bot App ID (`TEAMS_BOT_ID`):** `PENDING_COMPANY_AUTHORIZATION`
- **Tenant ID (`TEAMS_TENANT_ID`):** `PENDING_COMPANY_AUTHORIZATION`
- **Messaging Endpoint:** `PENDING_COMPANY_AUTHORIZATION`
- **Authentication Mode:** `production` (Bot Framework JWT + Tenant Pinning + HTTPS `serviceUrl` + HMAC-SHA256 backend auth)
