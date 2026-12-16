# Module 20 Test Report — Production Deployment Preparation and Company Handover

**Status:** `INDEPENDENT DEVELOPMENT COMPLETE — COMPANY INTEGRATION AND PRODUCTION ACCEPTANCE PENDING`
**Date:** 2026-12-16
**Branch:** `feature/sarathi-teams-production`

## 1. Evaluation Gap Resolution (Modules 19B & 19C)
- **Metric Consistency:** Fixed `Recall@1` in `eval_19c.py` to use fraction-of-expected-records (`0.4190 <= Recall@3 0.6048 <= Recall@5 0.6238`) and reported `Hit@1` (`0.6286`) separately.
- **Full 60-Question Accounting:** `8` exact Jira (`8/8`) + `35` retrieval + `5` low-relevance abstention (`5/5`) + `6` unauthorized (`6/6`) + `6` prompt injection (`6/6`) = `60`.
- **Bidirectional Dependency Links:** Updated [pipeline.py](file:///d:/Pearl_Thoughts/sarathi-rag-demo/backend/app/retrieval/pipeline.py) to match `EntityLink` on both `source_entity_id` and `target_entity_id`.
- **Honest Baseline Note:** The 60-question retrieval evaluation ran on the post-19B pipeline; no fabricated pre-19B 60-question historical baseline is claimed. Latency/token before-vs-after comparisons (`-73.4%` 1-req wall, `-42` max prompt tokens) were measured directly on identical local synthetic queries.

## 2. Deployment, Seed-Token & Full Backup/Restore Verification
- **Static YAML & Settings Validation:** `yaml.safe_load` passed for `.github/workflows/ci.yml` and `deploy/docker-compose.staging.yml`. All `deploy/env/*.env.example` files (`21`–`35` keys) matched `Settings.model_fields` with `unknown=[]`. Dockerfiles were statically authored (Docker Desktop not installed locally).
- **Seed-Token Check:** `JIRA_SEED_TOKEN` is absent from `.env`. `GITHUB_SEED_TOKEN` is still non-empty in local gitignored `.env` and is flagged for manual revocation on GitHub and removal from `.env`.
- **Full `postgres_admin` Backup & Restore (`sarathi_restore_test`):**
  - `pg_dump -Fc` produced `487.8 KB`; `pg_restore --exit-on-error` restored cleanly into disposable `sarathi_restore_test` (dropped after verification).
  - Verified restored counts: `alembic_version=0005_durable_jobs`, `source_records=535`, `source_revisions=1628`, `chunks=406`, `chunk_embeddings_bge_small_en_v15_384=45`, `delivery_episodes=11`, `pg_policies=15`.
  - Verified `sarathi_app` RLS isolation on restored DB: `0` rows returned with unset context vs `341` rows with `demo-payment` context.

## 3. Final Regression Results
- **Backend (post-bidirectional `EntityLink`):** `ruff check .` passed (`All checks passed!`); `pytest -q --tb=short` -> **62 passed, 1 warning in 117.71s**.
- **Teams Bot:** `ruff check .` passed; `pytest -v` -> **13 passed, 7 warnings** (`8.00s`).
- **Frontend:** `npm run lint`, `npm run typecheck`, `npm run build`, and `vitest` (**4 passed**) exited `0`.
- **Total Automated Tests:** **79 / 79 passing**.
