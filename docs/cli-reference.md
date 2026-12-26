# CLI Reference

The `promptbench` CLI (`promptbench.cli:main`) provides seven subcommands for deterministic evaluation, regression gating, model generation, provider comparison, semantic judging, and RAG evaluation.

## Exit Codes

| Exit Code | Meaning |
| --- | --- |
| `0` | Success (all checks passed, regression gate passed, all RAG cases faithful, or at least one provider target succeeded). |
| `1` | Evaluation/gate failure (failed deterministic check in `run`, failed regression threshold in `regress` or `compare --fail-on-regression`, unfaithful RAG case in `rag`, or all targets failed in `compare-providers`). |
| `2` | Usage, data validation (`DataError`), provider (`ProviderError`), I/O (`OSError`), or value (`ValueError`) error. |

---

## `promptbench run`

Evaluate a saved output set against test cases using deterministic checks.

```bash
promptbench run <cases> <outputs> [--report PATH] [--csv PATH] [--html PATH] [--tag TAG ...]
```

### Arguments & Options

- `cases` (required): Path to test cases (`.jsonl` or `.json`).
- `outputs` (required): Path to saved outputs (`.jsonl`).
- `--report PATH`: Write full JSON report (`summary` + `results`).
- `--csv PATH`: Write CSV report with formula-injection sanitization.
- `--html PATH`: Write standalone HTML report.
- `--tag TAG` (repeatable): Filter cases to those matching at least one specified tag. Errors with exit code `2` if no cases match.

### Tested Example

```bash
promptbench run examples/sample_cases.jsonl examples/sample_outputs.jsonl --report report.json --csv report.csv --html report.html
```

---

## `promptbench compare`

Compare baseline and candidate output sets on the same test cases.

```bash
promptbench compare <cases> <baseline> <candidate> [--report PATH] [--fail-on-regression] [--min-pass-rate FLOAT] [--max-drop FLOAT] [--max-new-failures INT]
```

### Arguments & Options

- `cases`, `baseline`, `candidate` (required): Paths to cases and baseline/candidate `.jsonl` output files.
- `--report PATH`: Write JSON comparison report.
- `--fail-on-regression`: Exit `1` if regression thresholds fail (also triggered automatically if `--min-pass-rate` is set, `--max-drop != 0.0`, or `--max-new-failures != 0`).
- `--min-pass-rate FLOAT`: Minimum allowed candidate pass rate (`0.0`–`1.0`, default `None`).
- `--max-drop FLOAT`: Maximum allowed pass rate drop from baseline (`0.0`–`1.0`, default `0.0`).
- `--max-new-failures INT`: Maximum allowed pass-to-fail regressions (default `0`).

### Tested Example

```bash
promptbench compare examples/sample_cases.jsonl examples/sample_outputs.jsonl examples/sample_outputs_candidate.jsonl --report comparison.json
```

---

## `promptbench regress`

Enforce regression thresholds between baseline and candidate outputs.

```bash
promptbench regress <cases> <baseline> <candidate> [--min-pass-rate FLOAT] [--max-drop FLOAT] [--max-new-failures INT] [--report PATH]
```

### Arguments & Options

- `cases`, `baseline`, `candidate` (required): Paths to cases and baseline/candidate `.jsonl` output files.
- `--min-pass-rate FLOAT`: Minimum candidate pass rate (`0.0`–`1.0`, default `None`).
- `--max-drop FLOAT`: Maximum allowed pass rate drop (`0.0`–`1.0`, default `0.0`).
- `--max-new-failures INT`: Maximum allowed pass-to-fail regressions (default `0`).
- `--report PATH`: Write JSON `RegressionReport`.

### Tested Example

```bash
promptbench regress examples/sample_cases.jsonl examples/sample_outputs.jsonl examples/sample_outputs_candidate.jsonl --min-pass-rate 0.5 --max-drop 0.5 --max-new-failures 1 --report regression.json
```

---

## `promptbench generate`

Call a hosted provider API sequentially for each test case and save outputs.

```bash
promptbench generate <cases> <outputs> --provider {openai,anthropic,gemini} --model MODEL [--metrics PATH] [--temperature FLOAT] [--max-tokens INT] [--timeout FLOAT] [--max-attempts INT] [--retry-backoff FLOAT]
```

### Arguments & Options

- `cases`, `outputs` (required): Input cases path and output `.jsonl` path.
- `--provider` (required): `openai`, `anthropic`, or `gemini`.
- `--model` (required): Provider model identifier.
- `--metrics PATH`: Write JSON generation metrics (latency, token usage).
- `--temperature FLOAT`: Sampling temperature `0.0`–`2.0` (default `0.0`).
- `--max-tokens INT`: Positive integer max output tokens (default `None`; Anthropic adapter defaults to `1024` when omitted).
- `--timeout FLOAT`: Per-request HTTP timeout in seconds (default `60.0`).
- `--max-attempts INT`: Maximum attempts per request, `1`–`10` (default `3`).
- `--retry-backoff FLOAT`: Base retry delay in seconds (default `1.0`).

### Example

```bash
promptbench generate examples/sample_cases.jsonl generated.jsonl --provider openai --model gpt-4.1-mini --metrics metrics.json
```

---

## `promptbench compare-providers`

Run and rank multiple `provider:model` targets over the same test cases.

```bash
promptbench compare-providers <cases> --target PROVIDER:MODEL [--target ...] [--temperature FLOAT] [--max-tokens INT] [--timeout FLOAT] [--max-attempts INT] [--retry-backoff FLOAT] [--continue-on-error] [--report PATH]
```

### Arguments & Options

- `cases` (required): Input cases path.
- `--target PROVIDER:MODEL` (required, repeatable): Target specification (e.g., `openai:gpt-4.1-mini`).
- `--continue-on-error`: Record target failures and continue instead of aborting on the first provider error.
- `--report PATH`: Write JSON comparison report with `ranking`, `targets`, and `per_case` outcomes.
- `--temperature`, `--max-tokens`, `--timeout`, `--max-attempts`, `--retry-backoff`: Same defaults as `generate`.

### Example

```bash
promptbench compare-providers examples/sample_cases.jsonl --target openai:gpt-4.1-mini --target anthropic:claude-3-5-haiku-latest --max-tokens 1024 --report providers.json
```

---

## `promptbench judge`

Score outputs semantically using an LLM judge.

```bash
promptbench judge <cases> <outputs> --provider {openai,anthropic,gemini} --model MODEL [--references PATH] [--rubric TEXT] [--report PATH] [--temperature FLOAT] [--timeout FLOAT] [--max-attempts INT] [--retry-backoff FLOAT]
```

### Arguments & Options

- `cases`, `outputs` (required): Input cases and outputs `.jsonl` paths.
- `--provider`, `--model` (required): Judge provider and model.
- `--references PATH`: JSONL file with `{"id": ..., "reference": ...}` records to enable `groundedness` scoring.
- `--rubric TEXT`: Custom evaluation rubric (default: `"Answer accurately, follow the prompt, and do not invent facts."`).
- `--report PATH`: Write JSON semantic report.
- `--temperature`, `--timeout`, `--max-attempts`, `--retry-backoff`: Same defaults as `generate`.

### Example

```bash
promptbench judge examples/sample_cases.jsonl generated.jsonl --provider openai --model gpt-4.1-mini --report semantic-report.json
```

---

## `promptbench rag`

Evaluate TF-IDF retrieval and token-overlap faithfulness over local `.txt`/`.md` documents.

```bash
promptbench rag <cases> --docs DIR [--answers PATH] [--top-k INT] [--chunk-size INT] [--overlap INT] [--faithfulness-threshold FLOAT] [--report PATH]
```

### Arguments & Options

- `cases` (required): RAG cases (`.jsonl` or `.json`).
- `--docs DIR` (required): Directory containing `.txt` and `.md` source documents.
- `--answers PATH`: Optional JSONL answers (`{"id": ..., "output": ...}`). If omitted, uses `case.answer` or the default extractive generator (top retrieved chunk).
- `--top-k INT`: Number of chunks to retrieve (default `3`).
- `--chunk-size INT`: Words per chunk (default `60`).
- `--overlap INT`: Overlapping words between chunks (default `15`).
- `--faithfulness-threshold FLOAT`: Minimum faithfulness score `0.0`–`1.0` to mark `is_faithful: true` (default `0.6`).
- `--report PATH`: Write JSON RAG evaluation report.

### Tested Example

```bash
promptbench rag examples/rag_cases.jsonl --docs ./examples/docs --top-k 3 --faithfulness-threshold 0.6 --report rag-report.json
```
