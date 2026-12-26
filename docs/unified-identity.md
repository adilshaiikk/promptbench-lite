# Unified Identity & Cloud Sync Guide (PromptBench Lite)

> **Current Production Status:** Cloud identity is **not yet activated** on `https://promptbench-lite.amplify.app/`. Without `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`, the app runs in local-only mode using browser `localStorage`.

## Architecture & Cross-Origin Behavior
- **Provider:** Supabase Auth + PostgreSQL (Row-Level Security) + Supabase Storage (`avatars` bucket) + `delete-account` Edge Function.
- **PKCE & Storage:** Uses `S256` PKCE (`?code=` exchange, immediate URL scrubbing via `history.replaceState`). Sessions default to `sessionStorage`; `localStorage` is opt-in ("Keep me signed in").
- **Origin Isolation:** `https://promptbench-lite.amplify.app/` and `https://adilshaiikk.github.io/*` have separate origins. Users share one account, profile, and password across all three apps, but sign in independently per origin (no automatic silent SSO).

## Production Environment Configuration (AWS Amplify)
1. Set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` in AWS Amplify Environment Variables (never set `SUPABASE_SERVICE_ROLE_KEY` in frontend builds).
2. Trigger a full Amplify rebuild (`npm run build` inlines `VITE_*` variables at build time).
3. Add `https://promptbench-lite.amplify.app/` to Supabase Auth Redirect URLs.

## Email Onboarding & ₹0/month SMTP Limitation
- Supabase Free built-in SMTP is limited to **2–4 emails/hour**.
- For ₹0/month production onboarding, **Brevo Free** offers **300 emails/day** (`smtp-relay.brevo.com:587`), requiring a verified sender/domain for reliable inbox delivery. Keep public self-registration gated until Custom SMTP is configured.

## Data Persistence, Privacy & Account Deletion
- **Cloud Sync & Consent Migration:** `pb_lite_workspaces`, `pb_lite_test_cases`, and `pb_lite_evaluation_runs` are isolated per user via RLS. Local data is preserved until `migrate_local_batch` is verified.
- **Account Export & Deletion:** Users can export their profile and workspace as JSON (`Export my data`) or permanently delete their account (`Delete account`), which removes `avatars/<uid>/*` via the Supabase Storage API and deletes `auth.users` (cascading all DB rows).
- **Backup Retention:** Supabase Free does not provide automated daily backups or PITR; any external logical backups retain deleted rows until rotated.
