# Microsoft Teams & Entra Permission Checklist (PearlThoughts Tenant)

**Security Rule:** Never paste passwords, MFA codes, client secrets, or tokens into chat or commit them to Git. No Microsoft Graph permissions or unauthorized app registrations are created without explicit approval.

---

## 1. Manually Verified Permissions & Tooling

| Item | Status | Notes |
|---|---|---|
| PearlThoughts Microsoft 365 login (`Nithes@pearlthoughts.com`) | **Manually Verified** | Signed into Teams UI and `teams` CLI (`teams status`: Logged in). |
| **Upload a custom app** (`Apps -> Manage your apps -> Upload an app`) | **Manually Verified** | Confirmed in Teams UI and `teams status` (`Sideloading: enabled`). |
| **Submit an app to your org** (`Apps -> Manage your apps -> Upload an app`) | **Manually Verified** | Available in Teams UI for org catalog submission. |
| **Microsoft Teams Developer Portal** (`https://dev.teams.microsoft.com/`) | **Manually Verified** | Accessible with PearlThoughts organizational account. |
| **Apps -> New app / Upload app** (Developer Portal) | **Manually Verified** | Available in Teams Developer Portal. |
| `teams app list` & Azure CLI check | **Verified (2026-12-10)** | `[]` (`No apps found.`); `Azure CLI: not installed`. |
| `Microsoft.devtunnel` (`1.0.2214+1f0bfebb14`) | **Authenticated (2026-12-10)** | `devtunnel.exe user show` (`C:\Users\ADMIN\AppData\Local\Microsoft\WinGet\Packages\Microsoft.devtunnel_Microsoft.Winget.Source_8wekyb3d8bbwe\devtunnel.exe`) confirmed: `Logged in as Nithes@pearlthoughts.com using Microsoft.` Tunnel not yet created/started. |
| Company Manifest URLs (`pearlthoughts.com`) | **HTTP Verified (2026-12-10)** | `https://pearlthoughts.com/` (`200`), `https://pearlthoughts.com/privacy/` (`200`), `https://pearlthoughts.com/terms` (`308 Permanent Redirect`). Applicability to Sarathi remains pending company confirmation. |
| Free Jira Cloud Workspace (`Sarathi Payment Engineering`) | **Manually Verified (2026-12-10)** | `https://nithesraa006-1796886487744.atlassian.net`, `JIRA_PROJECT_KEY=PAY`, `JIRA_BOARD_ID=3`, Kanban, Free (1 user, 0 work items). API auth & live connector **deferred to Module 18**. |

---

## 2. Verified Blocker & Pending Actions

| # | Action / Blocker | Required For | Status |
|---|---|---|---|
| 1 | **BLOCKER — Entra ID App Registration (`403 Forbidden`):** `teams app create --teams-managed --sign-in-audience myOrg --name Sarathi` failed with `Failed to create AAD app: 403 Forbidden`. PearlThoughts Entra ID restricts non-admin users from registering Entra applications. **Admin action needed:** Grant `Nithes@pearlthoughts.com` `Application Developer` (or enable user app registration), OR have an Entra/Teams Admin create the single-tenant (`myOrg`) Entra App Registration + Bot and provide `TEAMS_BOT_ID`, `TEAMS_BOT_SECRET`, and `TEAMS_TENANT_ID` securely out-of-band. | Module 15 | **BLOCKED — IT/Entra Admin Required** |
| 2 | **HTTPS Dev Tunnel creation & start** (only after Entra app registration blocker is resolved; use absolute `devtunnel.exe` path for port `3978`). | Module 15–16 | **Auth Verified; Tunnel Deferred Until Registration Unblocked** |
| 3 | **Confirm applicability of `pearlthoughts.com` privacy/terms URLs** to the internal Sarathi Teams pilot app. | Module 15 (`manifest.json`) | Pending company confirmation |
| 4 | **Designate the existing PearlThoughts Microsoft Teams test channel** (channel ID & pilot user AAD IDs; no confidential company data in synthetic pilot). | Module 16 | Manager approved using existing PearlThoughts channel; channel ID pending |
| 5 | **Verify bot installation permissions** in the designated test team/channel and group chat (`personal`, `team`, `groupChat` scopes). | Module 16 | Pending verification |
| 6 | **Jira Cloud API auth, synthetic issue population & live Jira connector + enterprise LLM / least-privilege Graph scopes** (preserve fixture connectors & RAG strategies until then). | Module 18 | **Deferred until Module 18** |
