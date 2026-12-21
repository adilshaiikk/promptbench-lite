"""Command-line interface for PromptBench Lite."""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
from .core import DataError,compare_results,evaluate_all,load_cases,load_outputs,summarize,write_csv_report,write_html_report
from .providers import ProviderError,generate_outputs,write_generation_files
from .semantic import evaluate_semantically,load_references,summarize_semantic

def build_parser():
    parser=argparse.ArgumentParser(prog="promptbench",description="Run repeatable prompt evaluations.")
    commands=parser.add_subparsers(dest="command",required=True)
    run=commands.add_parser("run",help="evaluate a saved output set")
    run.add_argument("cases",type=Path); run.add_argument("outputs",type=Path); run.add_argument("--report",type=Path)
    run.add_argument("--csv",type=Path); run.add_argument("--html",type=Path); run.add_argument("--tag",action="append")
    compare=commands.add_parser("compare",help="compare baseline and candidate output sets")
    compare.add_argument("cases",type=Path); compare.add_argument("baseline",type=Path); compare.add_argument("candidate",type=Path); compare.add_argument("--report",type=Path)
    generate=commands.add_parser("generate",help="call a model and save outputs for evaluation")
    generate.add_argument("cases",type=Path); generate.add_argument("outputs",type=Path)
    generate.add_argument("--provider",choices=["openai","anthropic","gemini"],required=True); generate.add_argument("--model",required=True)
    generate.add_argument("--metrics",type=Path); generate.add_argument("--temperature",type=float,default=0.0); generate.add_argument("--timeout",type=float,default=60.0); generate.add_argument("--max-attempts",type=int,default=3,help="maximum attempts per request (1-10)"); generate.add_argument("--retry-backoff",type=float,default=1.0,help="base retry delay in seconds")
    judge=commands.add_parser("judge",help="score outputs semantically using a judge model")
    judge.add_argument("cases",type=Path); judge.add_argument("outputs",type=Path)
    judge.add_argument("--provider",choices=["openai","anthropic","gemini"],required=True); judge.add_argument("--model",required=True)
    judge.add_argument("--references",type=Path,help="JSONL records with id and reference fields for groundedness checks")
    judge.add_argument("--rubric",default="Answer accurately, follow the prompt, and do not invent facts.")
    judge.add_argument("--report",type=Path); judge.add_argument("--temperature",type=float,default=0.0); judge.add_argument("--timeout",type=float,default=60.0); judge.add_argument("--max-attempts",type=int,default=3); judge.add_argument("--retry-backoff",type=float,default=1.0)
    return parser

def main(argv:list[str]|None=None)->int:
    args=build_parser().parse_args(argv)
    try:
        cases=load_cases(args.cases)
        if args.command=="generate":
            records=generate_outputs(cases,args.provider,args.model,args.temperature,args.timeout,args.max_attempts,args.retry_backoff)
            write_generation_files(records,str(args.outputs),str(args.metrics) if args.metrics else None)
            print(json.dumps({"generated":len(records),"provider":args.provider,"model":args.model,"outputs":str(args.outputs),"metrics":str(args.metrics) if args.metrics else None},indent=2)); return 0
        if args.command=="judge":
            refs=load_references(args.references) if args.references else {}
            results=evaluate_semantically(cases,load_outputs(args.outputs),args.provider,args.model,args.rubric,refs,args.temperature,args.timeout,args.max_attempts,args.retry_backoff)
            report={"summary":summarize_semantic(results),"results":[r.to_dict() for r in results],
                    "groundedness_checked":bool(refs),"judge_provider":args.provider,"judge_model":args.model}
            rendered=json.dumps(report,indent=2,ensure_ascii=False)
            if args.report: args.report.write_text(rendered+"\n",encoding="utf-8")
            print(rendered); return 0
        if args.command=="run":
            if args.tag:
                wanted=set(args.tag); cases=[c for c in cases if wanted.intersection(c.tags)]
            results=evaluate_all(cases,load_outputs(args.outputs))
            report={"summary":summarize(results),"results":[r.to_dict() for r in results]}
            if args.csv: write_csv_report(results,args.csv)
            if args.html: write_html_report(results,args.html)
            rendered=json.dumps(report,indent=2,ensure_ascii=False)
            if args.report: args.report.write_text(rendered+"\n",encoding="utf-8")
            print(rendered); return 0 if report["summary"]["passed"]==len(results) else 1
        baseline=evaluate_all(cases,load_outputs(args.baseline)); candidate=evaluate_all(cases,load_outputs(args.candidate))
        rows=compare_results(baseline,candidate)
        report={"baseline":summarize(baseline),"candidate":summarize(candidate),
          "candidate_wins":sum(r.winner=="candidate" for r in rows),"baseline_wins":sum(r.winner=="baseline" for r in rows),
          "ties":sum(r.winner=="tie" for r in rows),"results":[{"id":r.id,"baseline_passed":r.baseline_passed,"candidate_passed":r.candidate_passed,"winner":r.winner,"baseline_failures":list(r.baseline_failures),"candidate_failures":list(r.candidate_failures)} for r in rows]}
        rendered=json.dumps(report,indent=2,ensure_ascii=False)
        if args.report: args.report.write_text(rendered+"\n",encoding="utf-8")
        print(rendered); return 0
    except (DataError,ProviderError,OSError,ValueError) as exc:
        print(f"promptbench: error: {exc}",file=sys.stderr); return 2

if __name__=="__main__": raise SystemExit(main())
