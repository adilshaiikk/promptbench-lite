# Phase 4 Production Readiness Guide (PromptBench Lite)

> **Status & Budget Constraint:** Cloud identity is **not yet activated** on `https://promptbench-lite.amplify.app/`. Production target cost is strictly **₹0/month** (AWS Amplify Free Tier + Supabase Free Tier + optional free SMTP relay). Without `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`, the React workspace runs in zero-Supabase-network local-only mode using browser `localStorage["pb-workspace"]`.

See also: [Unified Identity & Cloud Sync](unified-identity.md), [Deployment](deployment.md), [Deployment Architecture](DEPLOYMENT_ARCHITECTURE.md), [Architecture](architecture.md), [Import & Export](import-export.md), and [Troubleshooting](troubleshooting.md).

---

## 1. Unified Identity Architecture

PromptBench Lite shares a single Supabase project and account model with **PromptBench** (`https://adilshaiikk.github.io/prompt-bench/`) and **Babel Translate** (`https://adilshaiikk.github.io/babel-translate/`).

- **Backend components:** Supabase Auth (GoTrue), PostgreSQL with Row-Level Security (RLS), Supabase Storage (`avatars` private bucket), and the `delete-account` Edge Function.
- **Client module:** [`src/identityClient.js`](../src/identityClient.js) uses direct `fetch` calls to Supabase REST/Auth/Storage/Functions endpoints with zero extra npm SDK dependencies.
- **Origin isolation:** `https://promptbench-lite.amplify.app/` and `https://adilshaiikk.github.io/*` have different browser origins. Users share **one account, profile, password, and email**, but authenticate independently per origin (no silent cross-origin SSO cookies).
- **Local-only fallback:** When `VITE_SUPABASE_URL` or `VITE_SUPABASE_ANON_KEY` is missing or empty, `identityClient.isConfigured()` returns `false`, `src/App.jsx` skips `restoreSession()`, and zero Supabase requests are made.
- **Sibling interfaces unchanged:**
  - **CLI (`promptbench`)** and **Python library**: local files only; unaffected by cloud identity.
  - **Streamlit (`web_app.py`)**: local SQLite (`.promptbench/workspace.sqlite3`); unaffected by cloud identity.
  - **Optional FastAPI (`api/main.py`)**: standalone Gemini proxy; unaffected by cloud identity.

---

## 2. Auth Guide

- **Supported flows:** Email/password registration, password sign-in, password reset (`/auth/v1/recover`), resend confirmation (`/auth/v1/resend`), email update (`/auth/v1/user`), password update, and OAuth PKCE (`S256` challenge/verifier via `startOAuthPkce` / `handlePkceCallback`).
- **PKCE URL scrubbing:** On callback (`?code=`, `?error=`, `?error_description=`, or hash tokens), `handlePkceCallback()` strips auth parameters with `window.history.replaceState(...)` immediately after parsing.
- **Session storage model:**
  - Default: `sessionStorage` (`pb-identity-session`), cleared when the browser tab closes.
  - Opt-in persistence: `localStorage` (`pb-identity-session` + `pb-identity-persist = "1"`) only when the user checks **Keep me signed in on this device**.
  - PKCE verifier: stored temporarily in `sessionStorage["pb-identity-pkce-verifier"]` and removed on callback or sign-out.
- **Token refresh & expiry:**
  - Proactive refresh triggers when `now >= expires_at - 60` seconds (`REFRESH_SKEW_SECONDS = 60`).
  - Reactive refresh triggers once on HTTP `401` from `authedRequest()`, then retries the original request.
  - Single-flight deduplication (`refreshPromise`) ensures concurrent callers share one refresh request.
  - If refresh fails (expired token, invalid response, or transient network error), the stored cloud session is cleared (`{ session: null, expired: true }`), while `localStorage["pb-workspace"]` is preserved.
- **Sign-out scopes:**
  - `local`: revokes only the current device session (`/auth/v1/logout?scope=local`).
  - `global`: revokes all sessions across devices (`/auth/v1/logout?scope=global`).
  - Both clear local session keys in `finally` even if the logout request fails offline.

---

## 3. Supabase Setup (Amplify + Redirects)

1. Copy [`.env.example`](../.env.example) to `.env.local` for local testing (never commit `.env.local`).
2. In the **Supabase Dashboard**:
   - Under **Authentication -> URL Configuration**, set **Site URL** to `https://promptbench-lite.amplify.app/`.
   - Add exact **Redirect URLs**:
     - `https://promptbench-lite.amplify.app/`
     - `http://localhost:5173/` (local Vite dev, if testing cloud auth locally)
   - Keep **Email confirmations** enabled so unconfirmed accounts cannot sign in before verifying ownership.
3. In **AWS Amplify Console** (`Hosting -> Environment variables`):
   - Set `VITE_SUPABASE_URL` (project URL, no trailing slash required).
   - Set `VITE_SUPABASE_ANON_KEY` (public anon/publishable key only).
   - **Never** set `SUPABASE_SERVICE_ROLE_KEY`, DB passwords, or SMTP credentials in Amplify frontend env vars.
4. Trigger a **full Amplify rebuild** ([`amplify.yml`](../amplify.yml) runs `npm ci` then `npm run build`). Vite inlines `VITE_*` variables at build time; changing env vars without rebuilding has no effect.

---

## 4. Database Schema

Schema baseline is defined by the hardened `0001_unified_identity_v2.sql` migration (shared across all three products):

| Table / Object | Purpose | Key Isolation / Hardening |
| --- | --- | --- |
| `profiles` | Shared display name, username, bio, `avatar_path`, `account_status` | RLS scoped to `id = auth.uid()`; `protect_profile_privileged_fields()` trigger prevents non-`service_role` edits to `id` / `account_status` |
| `user_preferences` | Default model/temperature and cross-app prefs | RLS scoped to `user_id = auth.uid()` |
| `pb_lite_workspaces` | PromptBench Lite cloud workspaces | RLS scoped to `user_id = auth.uid()`; `UNIQUE (id, user_id)` for composite FK integrity |
| `pb_lite_test_cases` | Cloud test cases (`case_key`, `prompt`, `raw_prompt`, `messages_json`, `variables_json`, `checks_json`, `tags_json`) | Composite FK `(workspace_id, user_id)` + RLS |
| `pb_lite_evaluation_runs` | Saved run summaries & `results_json` (client pushes latest 50 runs) | Composite FK `(workspace_id, user_id)` + RLS |
| `rpc/migrate_local_batch` | Idempotent local-to-cloud migration RPC | `SECURITY DEFINER`, `SET search_path = public, extensions`, `auth.uid()` enforcement, `EXECUTE` granted only to `authenticated` |
| `storage.buckets` (`avatars`) | Private avatar bucket (`<= 2 MiB`, PNG/JPEG/WebP only) | Policies restrict `SELECT`/`INSERT`/`UPDATE`/`DELETE` to `{auth.uid()}/avatar.<ext>` |
| `functions/v1/delete-account` | Authenticated account deletion endpoint | Removes `auth.users` row via admin privilege, cascading all owned DB rows |

> **Schema note:** Live PostgreSQL RLS/storage verification requires `psql`/`supabase` access against the target project and is separate from frontend unit tests.

---

## 5. Security Architecture

- **Content Security Policy ([`index.html`](../index.html)):**
  - `default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'`
  - `connect-src 'self' https://*.supabase.co https://text.pollinations.ai`
  - `img-src 'self' data: blob: https://*.supabase.co`
  - `style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com data:`
- **Zero privileged secrets in frontend:** Only `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` are read by `getIdentityConfig()`. No `service_role` keys, JWTs, or API secrets are committed or bundled.
- **Avatar upload defense in depth:** Client-side `validateAvatarBytes()` checks:
  - Non-empty and `<= 2 MiB` (`2,097,152` bytes).
  - Blocks `image/svg+xml` MIME and `<svg` / `<?xml` payloads.
  - Verifies magic bytes for PNG (`89 50 4E 47`), JPEG (`FF D8 FF`), and WebP (`RIFF....WEBP`).
  - Uses signed URLs from a private bucket rather than a public bucket.
- **XSS & prototype pollution hygiene:** React escapes rendered text by default; `parseImportDataset` strips `__proto__` from imported variables (covered by `tests/frontend.test.mjs`).
- **Rate-limit resilience:** `signUp`, `resetPasswordForEmail`, and `resendConfirmation` normalize HTTP `429` into explicit retryable errors (`err.status === 429`, `err.retryable === true`).

---

## 6. Privacy Guide

- **Local-only mode:** Test cases, outputs, and run history remain solely in browser `localStorage["pb-workspace"]`. No account data leaves the browser.
- **Cloud sync mode (opt-in):** Only after explicit sign-in and action (Push, Migrate with consent checkbox, or Profile save) is data sent to Supabase.
- **Free AI generation warning:** The **Generate** tab sends prompt text to the third-party keyless endpoint `https://text.pollinations.ai/openai`. The UI warns users **not to send confidential data** there.
- **Account deletion & retention transparency:** Deleting an account removes live database rows via cascade and deletes avatar objects via the Storage API. External logical backups retain deleted records until rotated.
- **Telemetry:** PromptBench Lite includes no third-party analytics trackers or ad SDKs.

---

## 7. Data Migration

- **Explicit consent required:** Both the migration banner and the **Cloud sync** tab display item counts (test cases, outputs, runs) and require checking the consent box before calling `migrate_local_batch`.
- **Idempotency:** `computeWorkspaceFingerprint()` hashes canonical `{ project, cases, outputs, runs }` with SHA-256 (FNV-1a fallback if `crypto.subtle` is absent). The fingerprint is sent as `p_fingerprint` and saved locally in `pb-identity-migrated-fp` **only after** the RPC succeeds.
- **Local preservation:** `localStorage["pb-workspace"]` is never deleted automatically by migration, sign-in, sign-out, or migration errors.
- **Retry on failure:** If `migrate_local_batch` fails (network, `500`, `503`), `pb-identity-migrated-fp` is not updated, `pb-workspace` stays intact, and the UI switches the button label to **Retry migration**.
- **Cloud push vs. pull behavior:**
  - `saveCloudWorkspace()` upserts the latest workspace, replaces `pb_lite_test_cases` and up to 50 `pb_lite_evaluation_runs`.
  - `loadCloudWorkspace()` loads workspace metadata, test cases, and up to 50 runs. Note: cloud `outputs` are currently returned as `{}` (test outputs are not stored individually in `pb_lite_test_cases` on pull).

---

## 8. Data Export

Users have two export paths:

1. **Workspace Backup (`Backup` button):** Exports `promptbench-workspace` JSON containing cases, outputs, runs, and project name from `localStorage`. Available in both local-only and cloud modes.
2. **Account Data Export (`Export my data` in Account -> Profile):** Exports `promptbench-lite-account-export.json` with this structure:

```json
{
  "exportedAt": "2026-12-26T00:00:00.000Z",
  "product": "promptbench-lite",
  "user": {
    "id": "00000000-0000-0000-0000-000000000000",
    "email": "user@example.com"
  },
  "profile": {
    "username": "demo",
    "display_name": "Demo User",
    "bio": "",
    "avatar_url": null
  },
  "workspace": {
    "project": "My first evaluation",
    "cases": [],
    "outputs": {},
    "runs": []
  }
}
```

- `handleExportAccountData()` wraps serialization and Blob download in `try/catch` and surfaces errors inside the Account modal (`accountError`).
- Dataset/report exports (JSON, CSV, HTML in CLI) remain documented in [Import, Export & Compatibility](import-export.md).

---

## 9. Account Deletion

1. User clicks **Delete account** in **Account -> Profile** and confirms the browser confirmation dialog (warns that deletion removes account, profile, avatar, and cloud workspaces across all three NVM products, leaves local browser data intact, and external backups may retain deleted rows until rotated).
2. `identityClient.deleteAccount()` executes in order:
   - Calls `restoreSession()` to verify an authenticated user ID.
   - Calls `deleteAvatar(uid)` to list and delete every object under `avatars/{uid}/*` via the Storage API, then patches `profiles.avatar_path = null`. Any non-`404` Storage error throws a retryable error (`err.retryable = true`, `err.stage = 'storage_cleanup'`).
   - Calls `POST /functions/v1/delete-account` with `{ "confirm": true }`.
   - Calls `clearStoredSession()` only after the Edge Function succeeds.
3. **Partial-failure safety:** If Storage cleanup fails, deletion stops before removing `auth.users` so no orphaned files remain silently. If `/functions/v1/delete-account` fails after avatar deletion, the account remains active and retrying `deleteAccount()` is safe (`deleteAvatar` tolerates empty lists and `404`s). Local `localStorage["pb-workspace"]` is never deleted.

---

## 10. Backup & Restore

- **Supabase Free limitation:** No automated daily backups or Point-in-Time Recovery (PITR).
- **Recommended ₹0/month database backup routine:** Run weekly logical `pg_dump` backups from an operator machine (using `SUPABASE_DB_URL` from an env var, never hardcoded), encrypt archives before storing off-device, and record SHA-256 checksums.
- **Browser workspace backup:** Users can click **Backup** to download JSON and **Restore backup** in **Test cases** to restore.
- **Deletion retention policy:** Document and rotate external backups on a fixed schedule (e.g., 30 days) so deleted users are purged from backup archives within the stated window.

---

## 11. Disaster Recovery

| Failure Scenario | Impact | Recovery Action |
| --- | --- | --- |
| Supabase Free 7-day inactivity pause | Auth & cloud sync unavailable (`503`/timeout) | App stays usable in local-only mode (`pb-workspace` intact). Pause is cleared in Supabase Dashboard -> **Restore project**. |
| Supabase outage / `502`/`503`/`504` | Cloud API calls fail with HTTP status error | Local evaluations, editing, and JSON backups continue unaffected. Retry cloud sync when healthy. |
| Corrupted browser workspace | Blank or broken initial state | Import last JSON backup via **Restore backup** or clear only `pb-workspace` after saving a copy. |
| Accidental DB loss / bad migration | Cloud rows missing or corrupted | Restore latest encrypted `pg_dump` backup to a clean Supabase project, verify RLS, update Amplify env vars, and rebuild. |
| Compromised anon key / leaked secret | Unauthorized traffic or abuse | Rotate keys in Supabase Dashboard (`service_role` immediately if exposed; reset anon key if needed), update Amplify env vars, rebuild. |

- **Suggested ₹0/month targets:** RPO up to 7 days (weekly logical backup); RTO ~1–4 hours (manual restore + Amplify rebuild).

---

## 12. Email Configuration (SMTP 429 + Gated Signup)

- **Supabase built-in SMTP:** Limited to **2 emails/hour (org members only)** and intended for testing only. Users quickly hit HTTP `429` (`email rate limit exceeded`) during bursts.
- **Client handling:** `identityClient.js` catches HTTP `429` in `signUp()`, `resetPasswordForEmail()`, and `resendConfirmation()` and throws a retryable `Error` (`status = 429`, `retryable = true`) with a clear wait-and-retry message.
- **Recommended ₹0/month Custom SMTP options:** **Brevo Free** (300 emails/day via `smtp-relay.brevo.com:587`) or **Resend Free** (3,000/month, 100/day) — both **require an owned custom domain** with SPF/DKIM/DMARC records (sending from `@gmail.com` fails DMARC alignment). Without a custom domain, **Gmail App Password SMTP** (500 recipients/day) is suitable only for closed-beta/invite-only testing; **MailerSend Free** requires a card on file and manual approval.
- **Gated-registration strategy:** Until Custom SMTP is verified in production, keep public self-registration gated or limited to invited testers so confirmation/reset flows do not exhaust the built-in hourly limit.
- **Do not commit SMTP credentials** anywhere in git or frontend env vars; configure them strictly inside Supabase Dashboard -> **Authentication -> SMTP Settings**.

---

## 13. Production Deployment

- **Hosting:** AWS Amplify static hosting via [`amplify.yml`](../amplify.yml):
  - `preBuild`: `npm ci`
  - `build`: `npm run build`
  - `artifacts.baseDirectory`: `dist`
- **Live URL:** `https://promptbench-lite.amplify.app/`
- **CI gates ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)):**
  - `web-smoke`: Streamlit compile + `tests/test_web_app.py`.
  - `test`: Python `3.10`–`3.13` pytest matrix + `python -m build` / `twine check` on `3.13`.
  - `frontend-build`: Node 20 `npm ci`, `node --test tests/frontend.test.mjs`, `npm run build`.
- **Release checklist before enabling cloud identity in prod:**
  1. Confirm Supabase schema, RLS, Storage policies, and `delete-account` Edge Function are verified on the target project.
  2. Configure Custom SMTP + SPF/DKIM/DMARC (or keep signup gated).
  3. Set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` in Amplify Console (zero secrets).
  4. Verify Redirect URLs in Supabase Auth match `https://promptbench-lite.amplify.app/`.
  5. Trigger Amplify rebuild and smoke-test sign-up, confirmation, sign-in, profile edit, avatar upload/delete, consent migration, export, sign-out, and account deletion on a disposable account.

---

## 14. Local Development

```bash
# Install frontend dependencies
npm ci

# Run frontend unit/regression tests
node --test tests/frontend.test.mjs

# Build production bundle (dist/)
npm run build

# Start Vite dev server (local-only mode unless .env.local is populated)
npm run dev
```

For Python CLI, FastAPI, Streamlit, and documentation tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

To test cloud identity locally without affecting production, copy [`.env.example`](../.env.example) to `.env.local` and point to a **dev** Supabase project only.

---

## 15. Troubleshooting

| Symptom | Likely Cause | Resolution |
| --- | --- | --- |
| Account modal says cloud identity is not configured | `VITE_SUPABASE_URL` or `VITE_SUPABASE_ANON_KEY` missing at build time | Set both in `.env.local` (dev) or Amplify Console (prod), then rebuild (`npm run build`). |
| Email rate limit exceeded (`429`) | Supabase built-in SMTP (2 emails/hr, org members only) exhausted | Wait before retrying, configure Custom SMTP (e.g., Brevo/Resend Free with a custom domain), and keep public signup gated. |
| Session expired unexpectedly | Token expired, refresh failed, or transient network error during refresh | Local `pb-workspace` is preserved; sign in again to resume cloud sync. |
| Avatar upload rejected | File `> 2 MiB`, SVG/XML payload, or mismatched magic bytes | Use a valid PNG, JPEG, or WebP image under 2 MiB. |
| Avatar deletion / account deletion fails at `storage_cleanup` | Transient Storage API error | Retry **Remove avatar** or **Delete account**; operation is idempotent. |
| OAuth callback fails (`Missing PKCE code verifier`) | Opened callback in a different tab/origin or cleared `sessionStorage` | Restart sign-in in the same tab and verify Supabase Redirect URL matches exact origin/path. |
| `tests/test_docs.py` fails after editing docs | New `docs/*.md` not linked in `README.md` and `docs/README.md`, broken link, or invalid JSON fence | Link the doc in both nav files, fix relative paths, and validate all `json` blocks. |

---

## 16. Operational Runbook

### Pre-Release / Change Window
- Verify branch CI is green (`frontend-build`, `web-smoke`, and Python matrix).
- Run secret scan before merging (confirm no `service_role`, JWTs, or SMTP passwords).
- Confirm `dist/` bundle builds cleanly without errors.

### Daily / Weekly Zero-Cost Ops Checks
- **Reachability:** Confirm HTTP `200` for `https://promptbench-lite.amplify.app/`.
- **Inactivity guard (Supabase Free):** Check project dashboard weekly or ensure lightweight health ping if approved to prevent 7-day auto-pause.
- **Weekly backup:** Run encrypted `pg_dump`, verify non-zero archive size + SHA-256 checksum, and rotate backups older than retention window.

### Incident Response
1. **Assess scope:** Determine if issue is frontend bundle, Amplify hosting, Supabase Auth/DB/Storage, SMTP rate limit, or third-party Pollinations endpoint.
2. **Protect user data:** Communicate that local-only workspace (`localStorage["pb-workspace"]`) continues working even during cloud outages.
3. **Mitigate quickly:** Roll back Amplify deployment to last known-good build if frontend regression; pause/gate public signup if SMTP `429` surge or abuse occurs.
4. **Rotate credentials** immediately if any privileged key exposure is suspected.
5. **Post-incident review:** Document root cause, affected flows, and add regression test coverage in `tests/frontend.test.mjs`.
