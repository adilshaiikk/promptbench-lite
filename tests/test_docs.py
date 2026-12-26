"""Documentation QA tests: internal links, images, and JSON snippets."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MARKDOWN_FILES = [
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    *sorted((ROOT / "docs").glob("*.md")),
]

LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
JSON_BLOCK_RE = re.compile(r"```json\s*\n(.*?)\n```", re.DOTALL)


def test_required_docs_and_images_exist() -> None:
    expected_docs = [
        ROOT / "README.md",
        ROOT / "CONTRIBUTING.md",
        ROOT / "docs" / "README.md",
        ROOT / "docs" / "installation.md",
        ROOT / "docs" / "cli-reference.md",
        ROOT / "docs" / "python-api.md",
        ROOT / "docs" / "evaluation-guide.md",
        ROOT / "docs" / "providers.md",
        ROOT / "docs" / "rag-guide.md",
        ROOT / "docs" / "import-export.md",
        ROOT / "docs" / "applications.md",
        ROOT / "docs" / "architecture.md",
        ROOT / "docs" / "deployment.md",
        ROOT / "docs" / "troubleshooting.md",
        ROOT / "docs" / "images" / "overview.png",
        ROOT / "docs" / "images" / "evaluation.png",
    ]
    for path in expected_docs:
        assert path.exists(), f"Missing expected documentation asset: {path}"
        assert path.stat().st_size > 0, f"Documentation asset is empty: {path}"


def test_internal_markdown_links_resolve() -> None:
    missing: list[str] = []
    for md_file in MARKDOWN_FILES:
        text = md_file.read_text(encoding="utf-8")
        for match in LINK_RE.finditer(text):
            target = match.group(1)
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            rel_path = target.split("#", 1)[0].split("?", 1)[0]
            if not rel_path:
                continue
            resolved = (md_file.parent / rel_path).resolve()
            if not resolved.exists():
                missing.append(f"{md_file.relative_to(ROOT)} -> {target}")
    assert not missing, f"Broken internal Markdown links: {missing}"


def test_json_code_blocks_are_valid() -> None:
    invalid: list[str] = []
    for md_file in MARKDOWN_FILES:
        text = md_file.read_text(encoding="utf-8")
        for idx, match in enumerate(JSON_BLOCK_RE.finditer(text), 1):
            snippet = match.group(1).strip()
            try:
                json.loads(snippet)
            except json.JSONDecodeError as exc:
                invalid.append(f"{md_file.relative_to(ROOT)} block #{idx}: {exc.msg}")
    assert not invalid, f"Invalid JSON code blocks: {invalid}"
