# Company Account & Credential Onboarding Checklist

## 1. Microsoft Entra ID
- [ ] Grant Application Developer permission or perform admin-managed app registration.
- [ ] Register Sarathi API (`ENTRA_API_AUDIENCE=api://sarathi-rag`, delegated scope `Sarathi.Read`) and SPA redirect URIs (`VITE_ENTRA_CLIENT_ID`, `VITE_ENTRA_TENANT_ID`).
- [ ] Configure `ENTRA_ALLOWED_TENANT_IDS`, `ENTRA_ALLOWED_SERVICE_PRINCIPALS`, and `ENTRA_OIDC_DISCOVERY_URL`.
- [ ] Populate `entra_identity_mappings` (`(tenant_id, oid)` -> `principals.id`) and `access_scopes`.

## 2. Microsoft Teams & Microsoft Graph
- [ ] Register Teams bot (`myOrg`), configure HTTPS messaging endpoint (`:3978/api/messages`), and package `teams-app/sarathi-teams-app.zip`.
- [ ] Approve pilot team & channel (`TEAMS_GRAPH_ALLOWED_TEAM_IDS`, `TEAMS_GRAPH_ALLOWED_CHANNEL_IDS`).
- [ ] Grant resource-specific `ChannelMessage.Read.Group` consent (or approved Graph permission) and verify revocation behavior.
- [ ] Configure `shared_conversation_audiences` for shared channels/group chats.

## 3. GitHub & Jira
- [ ] Configure repository-scoped read-only GitHub token (`GITHUB_READ_TOKEN`) and allowlisted `GITHUB_REPOSITORY` / `GITHUB_BRANCH` / `GITHUB_PATH_PREFIX`.
- [ ] Configure read-only Jira API token (`JIRA_READ_TOKEN`), `JIRA_BASE_URL`, `JIRA_CLOUD_ID`, and `JIRA_PROJECT_KEY`.

## 4. LLM Provider Policy
- [ ] **Important:** Free-tier Gemini (`LLM_PROVIDER=gemini`) is strictly blocked in `APP_MODE=live` and `ALLOW_LIVE_CONNECTORS=true`.
- [ ] Configure an approved enterprise LLM or internal Ollama (`LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`) before enabling company-data generation.

## 5. Manager Demonstration Sequence (Using Existing Live Synthetic Pilot & Screenshots)
1. **Architecture & Security Overview:** Walk through [final-project-handover.md](file:///d:/Pearl_Thoughts/sarathi-rag-demo/docs/final-project-handover.md) (PostgreSQL RLS, least-privilege `sarathi_app`, synthetic-only Gemini guard).
2. **React Dashboard — Live Jira Grounded Answer:** Show [11-jira-live-react-grounded.png](file:///d:/Pearl_Thoughts/sarathi-rag-demo/docs/test-reports/screenshots/11-jira-live-react-grounded.png) (`PAY-104` alias -> live Jira `PAY-1` citation).
3. **Teams Agents Playground — Cross-Source Jira + Teams + GitHub:** Show [12-jira-live-playground-cross-source.png](file:///d:/Pearl_Thoughts/sarathi-rag-demo/docs/test-reports/screenshots/12-jira-live-playground-cross-source.png) and [13-github-live-cross-source.png](file:///d:/Pearl_Thoughts/sarathi-rag-demo/docs/test-reports/screenshots/13-github-live-cross-source.png) (commit-pinned GitHub citations + live Jira + Teams evidence).
4. **Operational & Evaluation Summary:** Present `60`-question evaluation (`8/8` exact SQL, `6/6` unauthorized blocked, `6/6` prompt injections blocked, `18.85 ms` warm P50) and `79/79` automated tests.
