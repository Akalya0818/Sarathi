# Microsoft Teams & Entra Permission Checklist (PearlThoughts Tenant)

**Security Rule:** Never paste passwords, MFA codes, client secrets, or tokens into chat or commit them to Git. No Microsoft Graph permissions or app registrations are created in Module 12.

---

## 1. Manually Verified Permissions

| Item | Status | Notes |
|---|---|---|
| PearlThoughts Microsoft 365 login | **Manually Verified** | Signed into Microsoft Teams with organizational account. |
| **Upload a custom app** (`Apps -> Manage your apps -> Upload an app`) | **Manually Verified** | Available in Teams UI for custom sideloading. |
| **Submit an app to your org** (`Apps -> Manage your apps -> Upload an app`) | **Manually Verified** | Available in Teams UI for org catalog submission. |
| **Microsoft Teams Developer Portal** (`https://dev.teams.microsoft.com/`) | **Manually Verified** | Accessible with PearlThoughts organizational account. |
| **Apps -> New app** (Developer Portal) | **Manually Verified** | Available in Teams Developer Portal. |
| **Apps -> Upload app** (Developer Portal) | **Manually Verified** | Available in Teams Developer Portal. |

---

## 2. Pending Manual Verification & Company Approvals

| # | Action (Manual by Developer / IT Admin) | Required For | Status |
|---|---|---|---|
| 1 | **Confirm Entra App / Bot registration permissions** — check if PearlThoughts Entra ID allows user app registrations or requires IT/Admin approval to create an App Registration (`Bot ID` + `Client Secret` / Managed Identity) and Azure Bot resource. | Module 15–16 | Pending verification |
| 3 | **Obtain approval for HTTPS development tunnel** (`devtunnel` or approved equivalent) pointing strictly to `127.0.0.1:3978` during live Teams pilot testing. | Module 16 | Pending approval |
| 4 | **Designate an approved Teams test channel** (e.g., a private pilot channel with only authorized testers, no confidential company data). | Module 16 | Pending approval |
| 5 | **Verify bot installation permissions** in the designated test team/channel and group chat (`team`, `groupChat`, `personal` scopes). | Module 16 | Pending verification |
| 6 | **Approve enterprise LLM & least-privilege Graph scopes** (only when moving beyond synthetic pilot data in Module 18; do NOT request broad org-wide Graph scopes). | Module 18 | Deferred until Module 18 |
