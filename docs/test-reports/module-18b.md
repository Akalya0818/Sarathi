# Module 18B Test Report — Live GitHub Synthetic Pilot Integration

**Status:** `APPROVED` (`GREEN SIGNAL MODULE 18B`, 2026-12-16)  
**Branch:** `feature/sarathi-teams-production`  
**Date:** 2026-12-16  

---

## 1. Verified Repository & Authentication

- **Repository:** `Nithesraa/sarathi-payment-demo` (`private: True`, `default_branch: main`, `path_prefix: docs`)
- **Token Verification:** Both `GITHUB_READ_TOKEN` (`Contents: Read-only`) and `GITHUB_SEED_TOKEN` (`Contents: Read and write`, temporary) returned `200 OK` on `GET /repos/Nithesraa/sarathi-payment-demo` and `GET /branches/main`, with `private_repos: ['Nithesraa/sarathi-payment-demo']`.
- **Default Runtime Mode:** `GITHUB_CONNECTOR_MODE=fixture` in `.env.example`; `live_synthetic` uses `GITHUB_READ_TOKEN` exclusively.

---

## 2. Synthetic Document Upload & Mapping

- **Seeding Script:** `scripts/seed_github_synthetic.py`
- **Durable Mapping:** `fixtures/github/demo-payment/live_doc_mapping.json`
- **Uploaded Documents (7 `.md` files under `docs/`, pinned to `commit_sha: 24ef78414639dbb5ea01b49546f7ca1647a48dc4`):**
  - `docs/analytics-export.md`, `docs/auth-architecture.md`, `docs/checkout-v1-legacy.md`, `docs/payment-release.md`, `docs/qa-acceptance-criteria.md`, `docs/rag-architecture-guide.md`, `docs/release-checklist.md` (zero secrets/source code/company data).
- **Idempotency:** Re-running `seed_github_synthetic.py` (`--dry-run`) returned `skip_existing` for all 7 files.

---

## 3. Live GitHub Sync, Commit-Pinned Citations & RAG Integration

- **Initial Live Sync (`GITHUB_READ_TOKEN`):** `total_records=7`, `new_revisions=7`, `tombstoned_records=8` (old fixture GitHub records tombstoned), `is_synthetic=True`, `sync_ms=4502.6`.
- **Chunking, Embeddings & Episodes:** `github_children=15`, `embeddings_created=15`, `total_chunks=43`, `episodes=9`, `rag_ms=5268.0`.
- **Active Source Counts in `demo-payment`:** `github: 7`, `jira: 9` (`PAY-1`..`PAY-9` live), `teams: 3` (`total_embeddings=43`).
- **Commit-Pinned Citations:** Every synced record carries `https://github.com/Nithesraa/sarathi-payment-demo/blob/24ef78414639dbb5ea01b49546f7ca1647a48dc4/docs/<file>.md`.

---

## 4. Mandatory Security & Regression Tests

| Suite | Command | Result |
|---|---|---|
| `backend` (includes `test_github_live_synthetic.py`) | `ruff check . && pytest -q` | `All checks passed!`, **`48 passed, 1 warning in 91.76s`** |
| `teams-bot` | `ruff check . && pytest -v` | `All checks passed!`, **`13 passed, 7 warnings in 5.18s`** |
| `frontend` | `npm run lint && npm run typecheck && npx vitest run tests --pool=forks --poolOptions.forks.singleFork && npm run build` | **`3 passed in 8.28s`**, `vite build` `✓ built in 2.88s` |

- **Mocked & Live Coverage (`backend/tests/test_github_live_synthetic.py`):**
  - SHA-256 provenance verification (`verify_live_github_synthetic_provenance`) & Gemini `ProvenanceGuardError` quarantine (`0` external LLM calls on modified/unmapped docs).
  - Repository & branch allowlist enforcement, `429 Retry-After`, truncated tree rejection (`truncated: true`), `.env` exclusion.
  - Incremental `compare/{base}...{head}` sync with rename & delete tombstones, `401` failed-scan preservation, `demo-restricted` RLS isolation, stale packet invalidation (`recheck_packet_freshness_and_auth` -> `False`), and cross-source packet verification (`github` + `jira` + `teams`).

---

## 5. Reversible Live Document Update & Bounded Live RAG Verification (2026-12-16)

1. **Reversible `docs/payment-release.md` Update (`Nithesraa/sarathi-payment-demo`):**
   - Original: `sha256=c6a4c3442011...`, `commit=24ef78414639`.
   - Modified (`commit=ec40d13870fe`): incremental sync (`GITHUB_READ_TOKEN`) recorded `new_rev=1`, `is_synthetic=False`, `ms=2059.3`, updated commit-pinned URL (`blob/ec40d13870fe8fd61a79150cd545645f543d0442/docs/payment-release.md`), invalidated `4` obsolete chunks + invalidated pre-update `EvidencePacket` (`recheck_packet_freshness_and_auth` -> `False`), and blocked the modified unapproved doc from Gemini (`ProvenanceGuardError`, `0` LLM calls).
   - Restored (`commit=09eede82bc0f`): incremental sync recorded `new_rev=0`, `is_synthetic=True`, `ms=2265.6`, restoring exact original SHA-256 and active counts `{'github': 7, 'jira': 9, 'teams': 3}`.
2. **Bounded 1-Call Live Gemini Demo (React Dashboard):**
   - Query `81fb6191-4a32-4264-9874-634d6a3da335` (`"Why is PAY-104's Friday release at risk even though Jira says In Progress?"`): `answered` via `gemini:gemini-3.5-flash-lite` in `6.39 s` (`Generation: 5.79 s`), saved as `docs/test-reports/screenshots/13-github-live-cross-source.png`. Exact Gemini call count: **`1`**.

---

## 6. Manual Action & Next Module

- **Revoke Temporary Write Token (`GITHUB_SEED_TOKEN`):** All approved GitHub writes and restoration are complete. `GITHUB_SEED_TOKEN` is no longer used and is ready for manual revocation in GitHub (**Settings → Developer settings → Personal access tokens → Fine-grained tokens**), and can be removed from `.env` (keep `GITHUB_READ_TOKEN` exclusively).
- **Next Module:** **Module 18C — Microsoft Teams Data Connector (fixtures/mocks)** after **`GREEN SIGNAL MODULE 18B`**.
