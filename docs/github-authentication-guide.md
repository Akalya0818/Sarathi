# Sarathi — GitHub Synthetic Pilot Repository & Token Guide (Module 18B)

**Target Repository:** `<your-github-username>/sarathi-payment-demo` (Private, personal GitHub account)  
**Default Branch:** `main` | **Allowed Path Prefix:** `docs` (`.md` / `.markdown` only)  
**Default Mode:** `GITHUB_CONNECTOR_MODE=fixture` (safe default; `live_synthetic` opt-in)

> **Security Rules:**
> - Never upload Sarathi source code, `.env` files, credentials, or company data to `sarathi-payment-demo`.
> - Never paste GitHub tokens into chat or commit `.env` to Git.
> - Use a repository-scoped **fine-grained personal access token** with **`Contents: Read-only`** for ongoing ingestion.

---

## 1. Create the Private Repository

1. Sign in to your personal GitHub account and create a new **Private** repository named **`sarathi-payment-demo`** (initialize with a `README` or empty on branch `main`).
2. Do **not** grant access to any other personal or company repositories.

---

## 2. Create Fine-Grained Personal Access Token(s)

Open **GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**:

1. **Read-Only Ingestion Token (`GITHUB_READ_TOKEN`):**
   - **Token name:** `sarathi-github-read-pilot`
   - **Expiration:** Short-lived (e.g., 7–30 days)
   - **Repository access:** **Only select repositories** → select **`sarathi-payment-demo`**
   - **Permissions (Repository permissions):** **`Contents: Read-only`** (Metadata: Read-only is selected automatically; no other permissions)
   - Copy the token directly into your gitignored `.env` as `GITHUB_READ_TOKEN=...`.
2. **Initial Document Upload (choose one):**
   - **Option A (Recommended):** Upload the 7 approved Markdown files under `docs/` directly via GitHub Web UI or your local `git push` using your personal Git credentials (no write token needed in `.env`).
   - **Option B:** Create a temporary short-lived fine-grained token (`GITHUB_SEED_TOKEN`) scoped to `sarathi-payment-demo` with `Contents: Read and write`, then revoke it immediately after upload.

---

## 3. Environment Variables for `.env`

Add to your gitignored `.env` file (keep `GITHUB_CONNECTOR_MODE=fixture` as default until `live_synthetic` is enabled):

```env
GITHUB_CONNECTOR_MODE=fixture
GITHUB_BASE_URL=https://api.github.com
GITHUB_REPOSITORY=<your-github-username>/sarathi-payment-demo
GITHUB_BRANCH=main
GITHUB_PATH_PREFIX=docs
GITHUB_READ_TOKEN=
```

---

## 4. Proposed Synthetic Document Upload List (7 Markdown Files)

Only these 7 approved synthetic Markdown documents from `fixtures/github/demo-payment/docs/` will be placed under `docs/` in `sarathi-payment-demo`:
1. `docs/analytics-export.md` (185 bytes)
2. `docs/auth-architecture.md` (309 bytes)
3. `docs/checkout-v1-legacy.md` (327 bytes)
4. `docs/payment-release.md` (733 bytes)
5. `docs/qa-acceptance-criteria.md` (508 bytes)
6. `docs/rag-architecture-guide.md` (2,772 bytes)
7. `docs/release-checklist.md` (279 bytes)
