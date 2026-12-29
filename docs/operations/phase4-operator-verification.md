# NVM Phase 4 — Operator Verification Pack (Development Only)

**Target project:** `ddbqugufzmexbxqoqzfp`  
**Region:** `ap-south-1`  
**Database:** PostgreSQL 17  
**Scope:** Read-only inspection and disposable tests. This document does not authorize production changes.

## Execution status

The connected GitHub tools can inspect repository state and CI, but this session has no connected Supabase SQL execution interface, Supabase CLI, `psql`, `pg_dump`, or `pg_restore`. Therefore live database, deployed Edge Function and backup/restore runtime verification cannot honestly be marked PASS here.

Do not paste database URLs, passwords, JWTs, anon keys or service-role keys into chat, issues, commits or logs.

## 1. Access and preflight

On an operator workstation, install PostgreSQL 17 client tools from the official PostgreSQL distribution for the operating system. Verify:

```bash
psql --version
pg_dump --version
pg_restore --version
```

Use the Supabase Dashboard for project `nvm-unified-identity-dev`. Confirm the project reference shown in the dashboard is exactly `ddbqugufzmexbxqoqzfp`. Do not use a production project.

For local shell work, set the database connection string in a protected environment variable using your operating system's secret manager or a non-committed local environment file. Never place the URL directly in shell history or command arguments.

## 2. Read-only schema inventory

Run in Supabase SQL Editor against the development project:

```sql
-- Public application tables and row-level security state.
select
  n.nspname as schema_name,
  c.relname as table_name,
  c.relrowsecurity as rls_enabled,
  c.relforcerowsecurity as force_rls
from pg_class c
join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public'
  and c.relkind in ('r', 'p')
order by c.relname;

-- Policies, including command, roles and expressions.
select
  schemaname, tablename, policyname, permissive,
  roles, cmd, qual, with_check
from pg_policies
where schemaname in ('public', 'storage')
order by schemaname, tablename, policyname;

-- Index definitions.
select schemaname, tablename, indexname, indexdef
from pg_indexes
where schemaname = 'public'
order by tablename, indexname;

-- Constraints and validation state.
select
  n.nspname as schema_name,
  c.relname as table_name,
  con.conname,
  con.contype,
  con.convalidated,
  pg_get_constraintdef(con.oid) as definition
from pg_constraint con
join pg_class c on c.oid = con.conrelid
join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public'
order by c.relname, con.conname;

-- Functions with security-definer and configured search_path metadata.
select
  n.nspname as schema_name,
  p.proname,
  pg_get_function_identity_arguments(p.oid) as arguments,
  p.prosecdef as security_definer,
  p.proconfig as function_settings,
  pg_get_userbyid(p.proowner) as owner
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
where n.nspname in ('public', 'storage')
order by n.nspname, p.proname;

-- Database size and current version.
select current_setting('server_version') as postgres_version,
       pg_size_pretty(pg_database_size(current_database())) as database_size;
```

Save the result output securely. Remove user data and sensitive values before sharing any report.

## 3. Migration history

Inspect the migration history in the Supabase Dashboard and confirm whether these migrations are applied, in order:

- `0001_unified_identity_v2.sql`
- `0002_phase4_hardening.sql`

If the migration history table is available, inspect it read-only:

```sql
select *
from supabase_migrations.schema_migrations
order by version;
```

Do not rerun a migration just because its source file exists. Compare the live schema with the migration definitions first. Do not manually edit migration history.

## 4. RPC inspection

Inspect the deployed `migrate_local_batch` function definition and grants:

```sql
select
  p.proname,
  pg_get_function_identity_arguments(p.oid) as arguments,
  p.prosecdef as security_definer,
  p.proconfig,
  pg_get_functiondef(p.oid) as definition
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public'
  and p.proname = 'migrate_local_batch';

select
  routine_schema, routine_name, grantee, privilege_type
from information_schema.routine_privileges
where routine_schema = 'public'
  and routine_name = 'migrate_local_batch'
order by grantee, privilege_type;
```

Review fixed `search_path`, caller identity enforcement, product allowlist, fingerprint validation, payload and batch caps, atomicity, idempotency and grants. Confirm PUBLIC and anon cannot execute the privileged RPC.

## 5. Three-user RLS test procedure

Do not use real accounts. Create three disposable test identities through an approved development-only test path. Keep credentials on the operator workstation.

Using each identity's own access token, call the relevant Supabase REST endpoints separately. Verify that User A cannot read, update, delete or create rows referencing User B's ownership. Repeat in the opposite direction and verify User C has no access to either user's records.

Important: running SQL Editor queries as a database administrator does not prove `auth.uid()`-based isolation. The requests must execute under the actual disposable users' JWTs. Never disable RLS to make a test pass.

Record the exact endpoint, HTTP method, expected status, observed status and synthetic record identifier. Do not record tokens.

## 6. Storage and account-deletion audit

In Supabase Dashboard:
1. Open Edge Functions.
2. Select `delete-account`.
3. Inspect the deployed source and deployment timestamp.
4. Compare it with the intended repository source.
5. Verify JWT validation, user identity derivation, explicit confirmation, service-role secret isolation, avatar cleanup under `avatars/{uid}/`, database deletion, error handling and logging.

Do not invoke deletion for a real account. If a disposable user is available, use it only after checking all test data and storage objects belong exclusively to that identity.

The client-side sequence is not proof that the deployed function independently cleans storage or safely deletes the authenticated account.

## 7. Disposable backup and restore

Use a local disposable PostgreSQL 17 instance, not the live shared Supabase database, as the restore target.

Example workflow (replace placeholders locally; do not commit or share secrets):

```bash
# Create a synthetic disposable database and synthetic records first.
# Set SUPABASE_DB_URL only in the protected local environment.
./backup.ps1 -Environment dev

# Inspect the archive.
pg_restore --list path/to/disposable-backup.dump

# Create a separate empty disposable restore database.
# Restore only to that separate local database.
pg_restore --exit-on-error --no-owner --dbname="$DISPOSABLE_RESTORE_URL" path/to/disposable-backup.dump
```

The actual script parameters and archive format must be checked against the current `backup.ps1` and `restore.ps1` before execution. Do not copy the example command blindly if the script uses a different format or output path.

Compare schema, row counts, constraints and checksums between the synthetic source and restored database. Do not restore over the source database.

A PostgreSQL logical dump does not automatically include Supabase Storage object binaries. Storage backup must be designed and verified separately.

## 8. Result classification

Use only these labels:

- **PASS:** Executed against the stated target and evidence captured.
- **FAIL:** Executed and an expected security or integrity property did not hold.
- **NOT TESTED:** Required execution was not performed.
- **BLOCKED:** A required tool, credential, permission or environment was unavailable.

Static SQL inspection is not live verification. A script parsing successfully is not proof of backup or restore. An Edge Function appearing in a client repository is not proof of the deployed function's source.

## 9. Current known boundary

This session has no Supabase connector, Supabase CLI, PostgreSQL client binaries or deployed Edge Function source access. Consequently:
- Live schema and RLS: NOT TESTED.
- Live migration RPC: NOT TESTED.
- Deployed `delete-account` source: NOT TESTED.
- Disposable `pg_dump`/`pg_restore` runtime: NOT TESTED.

All four remain explicit backend release gates. Do not represent them as passed.
