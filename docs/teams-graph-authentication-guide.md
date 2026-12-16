# Sarathi — Microsoft Graph Teams Data Connector Guide (Module 18C)

**Status:** Implemented & Mock-Verified (`TEAMS_CONNECTOR_MODE=fixture` default; live company attachment pending Entra registration & RSC/Graph consent)  
**Supported Graph Endpoints:**
- `GET /teams/{team-id}/channels/{channel-id}/messages?$top=50`
- `GET /teams/{team-id}/channels/{channel-id}/messages/{message-id}/replies?$top=50`

---

## 1. Minimum Permissions & Resource-Specific Consent (RSC)

- **Preferred (Least-Privilege):** **`ChannelMessage.Read.Group`** (Resource-Specific Consent declared in Teams app manifest `authorization.permissions.resourceSpecific` so Sarathi can read messages ONLY in the specific team where the app is installed — never organization-wide!).
- **Do NOT request:** `ChannelMessage.Read.All`, `Chat.Read.All`, `Files.Read.All`, or organization-wide Graph permissions. Private chats and file attachments are out of scope.

---

## 2. Required Identifiers & `.env` Configuration

Once PearlThoughts Entra Admin approves the app registration and designated test channel, set in `backend/.env` (never commit `.env` or paste secrets in chat):

```env
TEAMS_CONNECTOR_MODE=live
TEAMS_GRAPH_BASE_URL=https://graph.microsoft.com/v1.0
TEAMS_GRAPH_TENANT_ID=<pearlthoughts-entra-tenant-uuid>
TEAMS_GRAPH_CLIENT_ID=<registered-entra-app-client-uuid>
TEAMS_GRAPH_CLIENT_SECRET=<client-secret-from-entra>
TEAMS_GRAPH_ALLOWED_TEAM_IDS=<approved-team-uuid>
TEAMS_GRAPH_ALLOWED_CHANNEL_IDS=<approved-channel-id>
```

---

## 3. Live Verification & Revocation Steps (When Company Access Arrives)

1. Verify token acquisition via `ClientCredentialsTokenProvider` and `GET /teams/{team-id}/channels/{channel-id}/messages?$top=5` (confirm `200 OK` on approved channel and `403`/`ConnectorError` on unrelated channels).
2. Run initial ingestion + chunking + BGE-Small indexing into an approved **non-Gemini** workspace (or enterprise LLM workspace in Module 18B/18): live Graph messages are marked `is_synthetic=False` (`live_graph_unverified`) and **permanently blocked from the free-tier Gemini provider** (`ProvenanceGuardError`).
3. **Troubleshooting & Revocation:**
   - `401 Unauthorized`: token expired or invalid client secret.
   - `403 Forbidden`: missing `ChannelMessage.Read.Group` RSC consent on the target team, or channel not in `TEAMS_GRAPH_ALLOWED_CHANNEL_IDS`.
   - To revoke access immediately: remove the app from the team in Teams Admin / Team Settings or revoke the client secret in Microsoft Entra ID.
