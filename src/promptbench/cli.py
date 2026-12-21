"""Command-line interface for PromptBench Lite."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import DataError, evaluate_all, load_cases, load_outputs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="promptbench", description="Run deterministic prompt-output checks.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="evaluate JSONL test cases against JSONL outputs")
    run_parser.add_argument("cases", type=Path, help="path to test cases JSONL")
    run_parser.add_argument("outputs", type=Path, help="path to model outputs JSONL")
    run_parser.add_argument("--report", type=Path, help="write a JSON report to this path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cases = load_cases(args.cases)
        outputs = load_outputs(args.outputs)
        results = evaluate_all(cases, outputs)
    except DataError as exc:
        print(f"promptbench: error: {exc}", file=sys.stderr)
        return 2

    passed = sum(result.passed for result in results)
    report = {
        "summary": {"total": len(results), "passed": passed, "failed": len(results) - passed},
        "results": [result.to_dict() for result in results],
    }
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.report:
        args.report.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
