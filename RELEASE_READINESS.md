# PromptBench Lite — Release Readiness

**Status:** Preparation only. No package, tag, release, or deployment has been published.

## Version surfaces
- Python distribution: `promptbench-lite` **0.8.0** (`pyproject.toml`).
- React/Vite workspace package metadata: **1.0.0** (`package.json`, private).
- These are separate version surfaces and must not be presented as one product version without an explicit versioning policy.

## Build and test commands
```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m build
python -m twine check dist/*
npm ci
npm test
npm run build
```

## Release checks still required
- Inspect wheel and sdist contents; confirm required package data and license files are included.
- Install the built wheel into a clean virtual environment and run CLI smoke tests.
- Exercise optional API and Streamlit extras independently.
- Run full Python suite in a clean environment; distinguish cold-start timeouts from reproducible failures.
- Confirm Python 3.10–3.13 compatibility rather than inferring it from classifiers.
- Confirm Amplify headers on the deployed preview; configuration-file presence is not proof of browser-observed headers.
- Re-run ecosystem verification after any sibling dependency pin update.

## Current release blockers
- Live Supabase schema/RLS verification and deployed account-deletion source audit remain unverified.
- Backup/restore runtime remains unverified.
- Public cloud registration remains gated.
- Release artifacts have not been built and inspected in this execution.

## Safety
No PyPI publish, Git tag, GitHub release, production deployment, or production configuration change is authorized by this preparation document.
