# Installation Guide

PromptBench Lite requires **Python 3.10 or newer**. The core package has **zero third-party runtime dependencies** (pure Python standard library).

## Standard Installation (PyPI)

Install the latest release in a virtual environment:

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade promptbench-lite
```

## Install from Source

```bash
git clone https://github.com/adilshaiikk/promptbench-lite.git
cd promptbench-lite
python -m pip install -e .
```

## Optional Extras

Defined in `pyproject.toml`:

| Extra | Command | Includes | Use When |
| --- | --- | --- | --- |
| Core only | `pip install promptbench-lite` | Pure stdlib CLI & Python library | Running `run`, `compare`, `regress`, `generate`, `compare-providers`, `judge`, `rag` |
| `[web]` | `pip install "promptbench-lite[web]"` | `streamlit>=1.36`, `altair>=5.0` | Running the Streamlit web app (`streamlit run web_app.py`) |
| `[api]` | `pip install "promptbench-lite[api]"` | `fastapi>=0.115,<1`, `uvicorn[standard]>=0.30,<1` | Running the optional FastAPI Gemini service (`uvicorn api.main:app`) |
| `[dev]` | `pip install -e ".[dev]"` | `pytest>=7.0`, `build>=1.2`, `twine>=5.0`, `httpx>=0.27` | Running tests and building distributions |

You can combine extras, for example:

```bash
python -m pip install -e ".[dev,api,web]"
```

## React Web Workspace (Frontend)

To develop or build the React workspace locally (requires Node.js 20+):

```bash
npm install
node --test tests/frontend.test.mjs
npm run build
```

To start the Vite dev server:

```bash
npm run dev
```

## Verify Installation

```bash
promptbench --help
python -c "import promptbench; print(promptbench.__version__)"
```

Run a quick check on the sample dataset (from the repository root):

```bash
promptbench run examples/sample_cases.jsonl examples/sample_outputs.jsonl
```

## Upgrade & Uninstall

Upgrade to the latest PyPI release:

```bash
python -m pip install --upgrade promptbench-lite
```

Uninstall:

```bash
python -m pip uninstall promptbench-lite
```

## Troubleshooting Installation

- **`promptbench` command not found:** Ensure your virtual environment is activated, or run `python -m promptbench.cli --help`.
- **Python version error:** Check `python --version`; PromptBench Lite requires `>=3.10`.
- **Missing `streamlit` or `fastapi`:** Install the corresponding extra (`[web]` or `[api]`).
