# Changelog

All notable changes to this project will be documented in this file.

## [0.8.0] - 2026-12-24

### Added
- Multi-provider comparison runner (`compare_providers`, `ProviderTarget`, and `promptbench compare-providers` CLI command)
- Configurable `max_tokens` across `generate_outputs` (Anthropic, OpenAI, Gemini) and `promptbench generate --max-tokens`
- Pure-stdlib RAG evaluation module (`promptbench.rag` and `promptbench rag` CLI command) with overlapping word chunking, TF-IDF cosine retrieval, Precision@K, Recall@K, MRR, context recall, and faithfulness scoring
- Regression testing module (`promptbench.regression`, `promptbench regress`, and `promptbench compare --fail-on-regression`) with pass-rate, drop, and new-failure thresholds plus non-zero exit codes
- Unit test suites `tests/test_rag.py`, `tests/test_regression.py`, and `tests/frontend.test.mjs`

### Fixed
- Fixed `forbiddenRegex` catch-true bug in `src/App.jsx` (`src/evalUtils.js`): invalid regex syntax errors are surfaced explicitly instead of falsely reporting a forbidden pattern match, and test-case editor validation rejects invalid regexes on save
- Added CSV formula injection sanitization (`=`, `+`, `-`, `@`, `\t`, `\r` prefixing) in `promptbench.core.write_csv_report` and `src/App.jsx`
- Unified schema importers across `promptbench.core.load_cases`, `promptbench.web_import.parse_case_upload`, and `src/App.jsx` to support `promptbench-lite/v1` JSON exports from `prompt-bench` (both `cases: [...]` and legacy `promptA`/`promptB` payloads)
- Added `AbortController` per-attempt timeout and bounded exponential retry to the React Pollinations generation fetch in `src/App.jsx`
