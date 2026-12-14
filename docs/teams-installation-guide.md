# Sarathi — Microsoft Teams Pilot Installation & Operations Guide

**Status:** Module 15 Preparation (Actual channel installation belongs to Module 16 after registration & packaging)

---

## 1. Local Pilot Runtime Startup & Shutdown

The pilot runtime starts **only** PostgreSQL (`127.0.0.1:5432`), FastAPI RAG backend (`127.0.0.1:8000`, 1 worker), and the authenticated Teams bot (`127.0.0.1:3978`). It does **not** start the React frontend or Agents Playground, and never registers apps or starts tunnels automatically.

- **Start Pilot Stack:**
  ```powershell
  cd D:\Pearl_Thoughts\sarathi-rag-demo
  .\scripts\start_teams_pilot.ps1
  ```
- **Stop Pilot Stack Safely:**
  ```powershell
  cd D:\Pearl_Thoughts\sarathi-rag-demo
  .\scripts\stop_teams_pilot.ps1
  ```

---

## 2. Module 16 Manual Installation Steps (After `GREEN SIGNAL MODULE 15`)

1. Confirm `teams-app/sarathi-teams-app.zip` has been built and validated by `.\scripts\package_teams_app.ps1` with zero `PENDING_` placeholders.
2. Start the pilot stack (`.\scripts\start_teams_pilot.ps1`) and the authorized `devtunnel host` on port `3978`.
3. In Microsoft Teams (signed in as `Nithes@pearlthoughts.com`):
   - Open **Apps → Manage your apps → Upload an app → Upload a custom app** (or **Submit an app to your org** if required by policy).
   - Select `teams-app/sarathi-teams-app.zip`.
   - Add Sarathi to the **manager-approved PearlThoughts Teams test channel** (or test in 1:1 personal chat first).
4. Record the verified channel ID and authorized pilot user AAD IDs in `backend/.env` (`TEAMS_PILOT_USER_IDS`, `TEAMS_PILOT_SHARED_CONVERSATIONS`) before running Module 16 live `@Sarathi` mention verification.
