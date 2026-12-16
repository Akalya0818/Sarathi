# Sarathi PostgreSQL Backup and Restore Guide

## 1. Roles & RLS Implications
- `sarathi_app`: Runtime role (non-superuser, non-owner, no `BYPASSRLS`).
- `sarathi_owner`: Alembic migration owner (`MIGRATION_DATABASE_URL`), intentionally lacks `CREATEDB` and `BYPASSRLS`.
- `postgres_admin`: Administrative role used **only** for initial database/extension creation and full `pg_dump` backups across `FORCE ROW LEVEL SECURITY` tables.

> **Verified Behavior:** Running `pg_dump` as `sarathi_owner` hits `ERROR: query would be affected by row-level security policy` on `FORCE ROW LEVEL SECURITY` tables unless `--schema-only` is used. Full data backups must run as `postgres_admin` (or a dedicated `BYPASSRLS` backup role).

## 2. Backup & Restore Procedures
1. **Schema-only backup (verified locally with `sarathi_owner`):**
   ```powershell
   pg_dump --schema-only -h 127.0.0.1 -p 5432 -U sarathi_owner -d sarathi -f sarathi_schema.sql
   ```
   Verified output: `55.2 KB`, `23` tables, `15` `ENABLE ROW LEVEL SECURITY`, `15` `FORCE ROW LEVEL SECURITY`, `15` policies.
2. **Full data backup (company admin):**
   ```bash
   pg_dump -Fc -h <host> -U postgres_admin -d sarathi -f sarathi_full.dump
   ```
3. **Restore to fresh database:**
   ```bash
   createdb -h <host> -U postgres_admin sarathi_restored
   pg_restore -h <host> -U postgres_admin -d sarathi_restored --no-owner sarathi_full.dump
   ```
4. **Alembic upgrade / rollback:**
   - Upgrade: `python -m alembic upgrade head` (runs under `MIGRATION_DATABASE_URL` / `sarathi_owner`).
   - Rollback one step: `python -m alembic downgrade -1`.
