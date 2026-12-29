# NVM Phase 5 — Parallel Repository Audit

**Date:** 2026-12-27  
**Scope:** Six active PRs; security-oriented source inspection, regression-test review, CI verification.  
**Cost:** ₹0. No agent-service credits, paid APIs, infrastructure or deployments used.

## Execution model

The connected environment exposes GitHub repository/PR/Actions operations, not a DeepCoder multi-agent runtime. Accordingly, six repository workstreams were executed concurrently through the connected GitHub tools. No claim is made that external AI agents were launched.

## Workstream findings

### 1. PromptBench Lite — identity and release readiness
- Inspected identity client session storage, PKCE callback, token refresh, signup, password recovery, avatar validation, migration RPC client and account deletion client.
- Session persistence defaults to sessionStorage; persistent storage is opt-in.
- Signup and password-recovery 429 responses are normalized as retryable.
- Avatar client validation checks PNG/JPEG/WebP signatures and rejects SVG.
- Migration payload remains client-side normalized; live server-side caps, grants and RLS still require Supabase verification.
- Existing latest-head CI and Verify v0.7 both SUCCESS; ecosystem immutable verification SUCCESS.
- No live database claim is made.

### 2. PromptBench — identity and local data
- Inspected PKCE verifier storage, auth callback URL handling, session persistence, refresh scheduling, 429 behavior, profile access and account deletion client flow.
- PKCE verifier is kept in session storage and removed before token exchange.
- Local-only operation remains separate from configured cloud identity.
- Existing latest-head CI SUCCESS.
- Live RLS, account deletion and email delivery remain unverified.

### 3. Babel Translate — identity and privacy
- Inspected session persistence, PKCE exchange, URL scrubbing, refresh scheduling, signup/recovery/resend rate-limit handling, avatar operations and deletion flow.
- Translation history disabled mode and explicit migration consent remain covered by the existing implementation and tests.
- Changed local preview startup to Python's built-in HTTP server to avoid an implicit package download.
- Existing latest-head CI SUCCESS.
- Provider behavior, SMTP and live backend tests remain release gates.

### 4. AETHER OS — browser injection and telemetry integrity
- Inspected dynamic HTML sinks, repository-card rendering, command palette, activity feed and local-storage use.
- Repository-card fields and command-palette labels/shortcuts are escaped before HTML interpolation.
- Activity feed uses textContent for audit/GitHub event text.
- Synthetic telemetry is visibly marked as simulated and can be disabled.
- Existing latest-head CI SUCCESS.
- No credentials were found in the inspected browser app excerpts; full repository secret scanning remains a separate check.

### 5. NEURAL — mathematical engine and DOM safety
- Inspected network initialization, activation validation, forward pass, loss/accuracy, backpropagation, numerical gradient checks and training loop.
- Existing tests cover deterministic initialization, known-answer forward pass, sigmoid/tanh/ReLU/softmax gradient parity, XOR convergence and additional datasets.
- Inspected DOM sinks: dynamic labels are primarily constructed with DOM nodes and textContent; command/inspector renderers require continued regression coverage.
- Existing latest-head CI SUCCESS.
- Additional extreme-dimension, non-finite target and large-network resource-bound tests remain recommended before claiming numerical hardening complete.

### 6. SIGNAL — DSP and browser safety
- Inspected FFT/DFT parity, coherent gain, SNR, Nyquist constraints, FIR filters, AM/FM/PULSE demodulation and Canvas render loop.
- Terminal output is rendered with textContent rather than interpolated HTML.
- Added a targeted FM demodulation polarity regression test. The prior test checked only positive/negative range, which could pass even if the recovered modulation waveform were inverted. The new test checks positive correlation with the expected delayed baseband modulation.
- Removed an unused intermediate variable in the FM demodulator.
- The new correlation test was independently simulated and produced approximately 0.989 correlation; CI on the latest commit SUCCESS.
- Product remains a browser simulation, not an SDR receiver.

## Latest PR state and CI

| Repository | PR | Latest HEAD | Draft | Mergeable | CI |
|---|---:|---|---|---|---|
| PromptBench Lite | #34 | `234cb9c47ec4442427655373c757b3605425c0a9` | No | Yes | CI SUCCESS; Verify v0.7 SUCCESS; Ecosystem Verification SUCCESS |
| PromptBench | #7 | `943c7be4186836fdf470f4687157572719e1021d` | No | Yes | SUCCESS |
| Babel Translate | #7 | `ceb45f45b5c3cee960c9fb64dd43728312627130` | No | Yes | SUCCESS |
| AETHER OS | #1 | `bd16e6974b83d13f63a6ad49bb8c9205ae1cfb67` | Yes | Yes | SUCCESS |
| NEURAL | #1 | `6b9796bc0feda370ce66ae2e4ae6d577b24c1d81` | Yes | Yes | SUCCESS |
| SIGNAL | #1 | `4c153a43cea6c4225a5b5336a4b4a742ed652657` | Yes | Yes | SUCCESS |

## Next priority queue

### P0 — backend proof
- Run live development Supabase schema/RLS/RPC inspection.
- Run disposable three-user authorization tests with real JWTs.
- Inspect deployed `delete-account` function source and cleanup behavior.
- Demonstrate backup and restore into a separate disposable database.

These cannot be performed with the currently connected GitHub-only tools. Do not claim PASS until executed.

### P1 — remaining code hardening
- Add NEURAL resource bounds for architecture dimensions/parameter count and reject non-finite dataset targets/inputs.
- Add SIGNAL invalid-input guards for FM carrier/deviation/margin parameters and test degenerate sample buffers.
- Expand AETHER OS tests for malformed GitHub API responses, untrusted URL schemes, malformed localStorage JSON and stale cache handling.
- Add browser-level keyboard/accessibility tests to all three static applications.

### P2 — release packaging
- Build and inspect PromptBench Lite wheel/sdist in CI; clean-install the wheel and test CLI.
- Verify optional API and Streamlit extras.
- Run clean-checkout test suites for all products.
- Confirm preview security headers in browser-observed responses, not only config files.

## Authorization boundary

No PR merged, no draft converted to ready, no release/tag published, no production deployment, no production Supabase mutation, no secret modification and no public signup activation occurred.


## Follow-up hardening executed after the initial audit

### SIGNAL
- Added finite/range validation to `constrainFmDeviation`; invalid carrier, deviation, sample-rate or margin values now return a safe zero bound instead of allowing NaN propagation.
- Added tests for NaN, Infinity, zero sample rate and invalid margins.
- Latest SIGNAL PR head: `64f307652e2b4d7e4e11ece4c44cf58aa1eb73c4`.
- Latest CI run 52011908763: **SUCCESS**.

### NEURAL
- Added a 16-layer limit, 1024-neuron per-layer limit and 100,000-parameter browser safety ceiling.
- Dataset validation now rejects more than 50,000 samples and non-finite input/target values.
- Added regression tests for NaN/Infinity data, excessive layer widths/depth and excessive parameter count.
- Latest NEURAL PR head: `ea97a5bd6fb10925183a6ae765b04556679eb7a9`.
- Latest CI run 52011957858: **SUCCESS**.

### PromptBench Lite
- Added the Phase 5 audit report to the existing PR branch.
- Latest CI run 52011877171 and Verify v0.7 run 52011877113 and Ecosystem Verification run 52011877112: **SUCCESS**.

These changes remain unmerged and confined to existing feature branches.


## Further parallel hardening and latest CI confirmation

### Ecosystem immutable lock refresh
The audit found that the ecosystem lock and workflow were still checking out older sibling-repository commits. Updated both `scripts/ecosystem-lock.json` and `.github/workflows/ecosystem-verify.yml` to the latest verified immutable SHAs:
- PromptBench: `943c7be4186836fdf470f4687157572719e1021d`
- NEURAL: `ea97a5bd6fb10925183a6ae765b04556679eb7a9`
- SIGNAL: `64f307652e2b4d7e4e11ece4c44cf58aa1eb73c4`

The workflow now validates the current hardened sibling revisions rather than stale commits.

### PromptBench auth rate-limit parity
- Added a dedicated regression test for HTTP 429 during signup and password reset.
- Both must return `status === 429`, `retryable === true`, and a clear rate-limit message.
- Latest PromptBench PR #7 head: `ad727f5f2c109f9e6d43e37ee17828a9c76b6ee6`.
- CI run 52012245380: **SUCCESS**.

### PromptBench Lite latest CI after lock refresh
- Latest PromptBench Lite head: `502fc49d551b126958dd7c03dfac07254dc833c6`.
- General CI run 52012141653: **SUCCESS**.
- Verify v0.7 run 52012141811: **SUCCESS**.
- Ecosystem Verification run 52012141671: **SUCCESS**, using the refreshed immutable lock and latest sibling SHAs.

### Remaining latest heads
- NEURAL: `ea97a5bd6fb10925183a6ae765b04556679eb7a9`, CI SUCCESS.
- SIGNAL: `64f307652e2b4d7e4e11ece4c44cf58aa1eb73c4`, CI SUCCESS.
- Babel: `ceb45f45b5c3cee960c9fb64dd43728312627130`, CI SUCCESS.
- AETHER OS: `bd16e6974b83d13f63a6ad49bb8c9205ae1cfb67`, CI SUCCESS.

All work remains on open feature PRs; no merge or production action was performed.


## Packaging CI and security-diff pass

### PromptBench Lite package installation smoke test
- Pinned `actions/checkout` and `actions/setup-node` in the main CI workflow to immutable verified SHAs.
- Extended the Python 3.13 packaging job to build wheel/sdist, run `twine check`, install the built wheel into a fresh virtual environment, import `promptbench`, and execute `promptbench --help`.
- This is a clean wheel-install/CLI smoke test, not a PyPI publish.
- Latest PromptBench Lite head: `0ded27f838a6721708091d129a4f8177e9432fbd`.
- General CI run 52012386982: **SUCCESS**.
- Verify v0.7 run 52012386999: **SUCCESS**.
- Ecosystem Verification run 52012386985: **SUCCESS**, with latest locked sibling SHAs.

### PromptBench auth regression
- Latest PromptBench head: `ad727f5f2c109f9e6d43e37ee17828a9c76b6ee6`.
- CI run 52012245380: **SUCCESS**.
- Dedicated signup and password-reset 429 tests added.

### Heuristic secret-pattern scan of six PR diffs
Scanned all six current PR diffs for private-key headers, AWS access-key patterns, JWT-shaped strings, service-role assignments and likely hardcoded API/SMTP credentials. No matches were found.

This is a targeted pattern scan only; it does not replace GitHub secret scanning or an external credential audit.

### Latest PromptBench Lite PR #34 head and checks
- `0ded27f838a6721708091d129a4f8177e9432fbd`
- CI: SUCCESS
- Verify v0.7: SUCCESS
- Ecosystem Verification: SUCCESS

All latest changes remain unmerged.
