# Sarathi — Jira Cloud Authentication & Scoped Token Guide (Module 18A)

**Target Jira Site:** `https://nithesraa006-1796886487744.atlassian.net`  
**Verified Cloud ID:** `62302185-8101-4933-9e34-3fd064c50c1c` (from `/_edge/tenant_info`)  
**API Gateway Base:** `https://api.atlassian.com/ex/jira/62302185-8101-4933-9e34-3fd064c50c1c`  
**Target Project / Board:** `JIRA_PROJECT_KEY=PAY` | `JIRA_BOARD_ID=3` (`Sarathi Payment Engineering`, Kanban, Free)

> **Security Rules:**
> - Never enter your Jira password anywhere in code or configuration.
> - Never paste API tokens into chat or commit `.env` to Git.
> - Use two separate, short-lived, narrowly scoped Atlassian API tokens: one temporary seeding token (revoked/expired after seeding) and one read-only ingestion token.

---

## 1. Minimum Required Scopes & Endpoints

| Purpose | API Endpoints Used | Minimum Classic Scopes (Scoped API Token) |
|---|---|---|
| **Read-Only Ongoing Sync (`JIRA_READ_TOKEN`)** | `GET /rest/api/3/myself`, `GET /rest/api/3/project/PAY`, `GET` / `POST /rest/api/3/search/jql`, `GET /rest/api/3/issue/{key}`, `GET /rest/api/3/issue/{key}/comment`, `GET /rest/api/3/issue/{key}/changelog` | `read:jira-work` (and `read:jira-user` if required by `/myself` or user display fields) |
| **Temporary Synthetic Seeding (`JIRA_SEED_TOKEN`)** | Same as above + `POST /rest/api/3/issue`, `POST /rest/api/3/issue/{key}/comment`, `POST /rest/api/3/issue/{key}/transitions`, `POST /rest/api/3/issueLink` | `read:jira-work`, `write:jira-work` |

*Note: Classic Jira API tokens (unscoped) call `https://nithesraa006-1796886487744.atlassian.net/rest/api/3/...` directly, whereas **API tokens with scopes** MUST call `https://api.atlassian.com/ex/jira/62302185-8101-4933-9e34-3fd064c50c1c/rest/api/3/...` using HTTP Basic Auth (`email:token`). Sarathi supports scoped gateway mode by default.*

---

## 2. Manual Steps to Create Your Scoped Atlassian API Tokens

1. Open [Atlassian Account Security → API tokens](https://id.atlassian.com/manage-profile/security/api-tokens).
2. Click **Create API token with scopes**.
3. **Token 1 (Read-Only Ingestion — `JIRA_READ_TOKEN`):**
   - Name: `sarathi-jira-read-pilot`
   - Expiration: short-lived (e.g., 7–30 days)
   - App: **Jira**
   - Scopes: **`read:jira-work`** (plus `read:jira-user` if prompted for `/myself`)
   - Click **Create**, copy the token, and paste it directly into `backend/.env` as `JIRA_READ_TOKEN=...`.
4. **Token 2 (Temporary Seeding — `JIRA_SEED_TOKEN`):**
   - Click **Create API token with scopes** again.
   - Name: `sarathi-jira-seed-temp`
   - Expiration: short-lived (e.g., 1–7 days; revoke immediately after seeding completes)
   - App: **Jira**
   - Scopes: **`read:jira-work`**, **`write:jira-work`**
   - Click **Create**, copy the token, and paste it directly into `backend/.env` as `JIRA_SEED_TOKEN=...`.

---

## 3. Environment Variables to Add Manually to `backend/.env` (or root `.env`)

Add the following lines to your gitignored `.env` file (do **not** share the token values here):

```env
JIRA_CONNECTOR_MODE=fixture
JIRA_BASE_URL=https://nithesraa006-1796886487744.atlassian.net
JIRA_CLOUD_ID=62302185-8101-4933-9e34-3fd064c50c1c
JIRA_AUTH_MODE=scoped_gateway
JIRA_PROJECT_KEY=PAY
JIRA_BOARD_ID=3
JIRA_USER_EMAIL=your-atlassian-email@example.com
JIRA_READ_TOKEN=
JIRA_SEED_TOKEN=
```

Once saved, reply to confirm your Jira credentials are in `.env` so we can verify `/rest/api/3/myself` and `/rest/api/3/project/PAY`, run the seeding dry-run, and implement Module 18A.
