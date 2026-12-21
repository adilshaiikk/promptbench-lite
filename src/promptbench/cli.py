"""Command-line interface for PromptBench Lite."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import (DataError, compare_results, evaluate_all, load_cases, load_outputs,
                   summarize, write_csv_report, write_html_report)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="promptbench", description="Run deterministic prompt-output checks.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="evaluate one output set")
    run.add_argument("cases", type=Path)
    run.add_argument("outputs", type=Path)
    run.add_argument("--report", type=Path)
    run.add_argument("--csv", type=Path, help="also write a CSV report")
    run.add_argument("--html", type=Path, help="also write a standalone HTML report")
    run.add_argument("--tag", action="append", help="only run cases carrying this tag (repeatable)")
    compare = commands.add_parser("compare", help="compare baseline and candidate output sets")
    compare.add_argument("cases", type=Path)
    compare.add_argument("baseline", type=Path)
    compare.add_argument("candidate", type=Path)
    compare.add_argument("--report", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cases = load_cases(args.cases)
        if args.command == "run":
            if args.tag:
                wanted = set(args.tag)
                cases = [case for case in cases if wanted.intersection(case.tags)]
            outputs = load_outputs(args.outputs)
            results = evaluate_all(cases, outputs)
            report = {"summary": summarize(results), "results": [r.to_dict() for r in results]}
            if args.csv:
                write_csv_report(results, args.csv)
            if args.html:
                write_html_report(results, args.html)
            passed = report["summary"]["passed"]
            rendered = json.dumps(report, indent=2, ensure_ascii=False)
            if args.report:
                args.report.write_text(rendered + "\n", encoding="utf-8")
            print(rendered)
            return 0 if passed == len(results) else 1

        baseline = evaluate_all(cases, load_outputs(args.baseline))
        candidate = evaluate_all(cases, load_outputs(args.candidate))
        comparisons = compare_results(baseline, candidate)
        report = {
            "baseline": summarize(baseline),
            "candidate": summarize(candidate),
            "candidate_wins": sum(row.winner == "candidate" for row in comparisons),
            "baseline_wins": sum(row.winner == "baseline" for row in comparisons),
            "ties": sum(row.winner == "tie" for row in comparisons),
            "results": [{"id": row.id, "baseline_passed": row.baseline_passed,
                         "candidate_passed": row.candidate_passed, "winner": row.winner,
                         "baseline_failures": list(row.baseline_failures),
                         "candidate_failures": list(row.candidate_failures)} for row in comparisons],
        }
        rendered = json.dumps(report, indent=2, ensure_ascii=False)
        if args.report:
            args.report.write_text(rendered + "\n", encoding="utf-8")
        print(rendered)
        return 0
    except (DataError, OSError, ValueError) as exc:
        print(f"promptbench: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
