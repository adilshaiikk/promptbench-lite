# Import, Export & Compatibility

PromptBench Lite supports portable dataset imports, output imports, report exports, and workspace backups across the CLI, React workspace, and Streamlit app.

## Dataset Import Formats

| Interface | Supported Formats | Accepted Field Aliases |
| --- | --- | --- |
| **CLI (`load_cases`)** | `.jsonl`, `.json` (array, `cases`, `test_cases`, single object, or `promptbench-lite/v1`) | `checks` or top-level `required`/`must_contain`, `forbidden`/`must_not_contain`, `regex`/`matches_regex`, `forbiddenRegex`/`must_not_match_regex`, `minChars`/`min_chars`, `maxChars`/`max_chars`, `tags`/`tag` |
| **React (`parseImportPackage`)** | `.json`, `.jsonl`, `.csv` | Same aliases plus `test_id`, `input`, `required phrases`, `required_phrases`, `forbidden phrases`, `forbidden_phrases`, `minimum characters`, `min chars`, `category`, `rawPrompt`, `messages`, `variables` |
| **Streamlit (`parse_case_upload`)** | `.json`, `.jsonl`, `.csv` | `id`/`test_id`, `prompt`/`input`, `required phrases`/`required_phrases`/`required`/`must_contain`, `forbidden phrases`/`forbidden_phrases`/`forbidden`/`must_not_contain`, `minimum characters`/`minimum_characters`/`min_chars`/`minChars` |

### `promptbench-lite/v1` Compatibility with PromptBench

PromptBench exports `promptbench-lite.json` packages with `"format": "promptbench-lite/v1"`.

When imported into PromptBench Lite:
- **Preserved:** `id`, rendered `prompt` (falling back to interpolated `rawPrompt` or structured `messages` with `system`/`developer`/`user` sections in React), `rawPrompt`, `messages`, `variables`, `tags`, `checks`, and `lastReport` metadata.
- **Transformed:** `tags` arrays are joined into the React workspace `tag` (`Category`) string while retaining `tags`.
- **Legacy `promptA` / `promptB` format:** If a `promptbench-lite/v1` payload has no `cases` array but defines `promptA` or `promptB`, both CLI (`extract_case_records`) and React (`extractImportRows`) convert them into `variant-a` and `variant-b` cases with `{{var}}` interpolation.
- **Intentionally ignored for scoring:** `lastReport` heuristic scores from PromptBench are kept as source metadata only (`importedMeta` in React) and are **not** treated as PromptBench Lite deterministic evaluation results. Cases without model outputs score `0%` (`Missing output` / `Missing response`) until outputs are supplied or generated.

## Model Output Import & Export

- **CLI (`load_outputs`):** `.jsonl` with `{"id": "...", "output": "..."}`.
- **React (`parseImportOutputs`):** `.json` (array, `outputs`, or `records`) and `.jsonl` with `id`/`test_id` and `output`/`response`/`text`. Exports `.jsonl` (`promptbench-outputs.jsonl`).
- **Streamlit (`parse_output_upload`):** `.json` (array, `outputs` array, or `{id: output}` object), `.jsonl`, and `.csv` (`id`, `output`/`response`). Reports missing and unused response IDs (`assess_output_coverage`).

## Workspace Backup & Restore

### React Workspace (`promptbench-web-workspace`)

- **Export:** Downloads `promptbench-workspace.json` with:
  - `"format": "promptbench-web-workspace"`, `"version": 1`, `"project"`, `"cases"`, `"outputs"`, `"runs"`, `"exported_at"`.
- **Restore:** Validates `format`, `version === 1`, unique case IDs, and replaces the current browser `localStorage` (`pb-workspace`) workspace.

### Streamlit Workspace (`promptbench-project`)

- **Export (`WorkspaceStore.export_workspace`):** Downloads JSON with `"format": "promptbench-project"`, `"version": 1`, `"project": {"name": ...}`, `"test_cases"`, `"runs"`.
- **Restore (`WorkspaceStore.import_workspace`):** Validates structure and creates a **new** SQLite project without overwriting existing projects.

## Error Handling

- Invalid JSON/JSONL syntax, duplicate IDs, non-UTF-8 files, invalid regex patterns, or `min_chars > max_chars` raise `DataError` (CLI) or `ValueError` / `Error` (Streamlit / React) with line or case-ID details.
