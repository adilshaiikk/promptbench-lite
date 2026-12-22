"""Shareable HTML report rendering for the PromptBench web interface."""

from __future__ import annotations

import html
from typing import Iterable, Mapping

from promptbench.core import EvaluationResult, summarize


def build_html_report(
    results: Iterable[EvaluationResult],
    title: str = "PromptBench Lite evaluation report",
    metadata: Mapping[str, str] | None = None,
) -> str:
    """Build a standalone, escaped HTML report with summary and case-level details."""
    items = list(results)
    summary = summarize(items)
    safe_title = html.escape(str(title))
    metadata_items = "".join(
        f"<li><span>{html.escape(str(key))}</span><strong>{html.escape(str(value))}</strong></li>"
        for key, value in (metadata or {}).items()
    )
    rows = []
    for result in items:
        status = "Passed" if result.passed else "Failed"
        status_class = "passed" if result.passed else "failed"
        failures = "".join(f"<li>{html.escape(str(reason))}</li>" for reason in result.failures)
        failure_content = f"<ul>{failures}</ul>" if failures else "<span class='muted'>No failed checks</span>"
        rows.append(
            "<tr>"
            f"<th scope='row'>{html.escape(str(result.id))}</th>"
            f"<td><span class='status {status_class}'>{status}</span></td>"
            f"<td>{failure_content}</td>"
            f"<td><pre>{html.escape(result.output or '')}</pre></td>"
            "</tr>"
        )
    rows_html = "".join(rows) or "<tr><td colspan='4' class='muted'>No test cases in this report.</td></tr>"
    rate = float(summary["pass_rate"])
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_title}</title>
<style>
:root{{--ink:#172033;--muted:#667085;--line:#e7eaf1;--accent:#6657e8;--surface:#fff;}}
*{{box-sizing:border-box}}body{{margin:0;background:#f5f6fb;color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}}
main{{max-width:1100px;margin:0 auto;padding:32px 20px 56px}}header{{background:linear-gradient(120deg,#171f35,#5144a9);color:white;border-radius:20px;padding:28px 32px;margin-bottom:20px}}
header p{{margin:4px 0 0;color:#e1e4f3}}h1{{font-size:clamp(24px,4vw,34px);line-height:1.15;margin:0}}h2{{font-size:18px;margin:0 0 14px}}
section{{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:20px;margin:16px 0;box-shadow:0 4px 14px #1f2a4d0a}}
.metrics{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}}.metric{{border:1px solid var(--line);border-radius:12px;padding:14px}}.metric span{{display:block;color:var(--muted);font-size:13px}}.metric strong{{font-size:24px}}
.track{{height:8px;border-radius:99px;background:#eceef4;overflow:hidden;margin-top:10px}}.track span{{display:block;height:100%;width:{rate:.1%};background:var(--accent)}}
.metadata{{display:flex;gap:12px;flex-wrap:wrap;padding:0;margin:0;list-style:none}}.metadata li{{display:flex;gap:6px;flex-wrap:wrap}}.metadata span{{color:var(--muted)}}
.table-wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;min-width:680px}}th,td{{padding:12px;text-align:left;vertical-align:top;border-top:1px solid var(--line)}}thead th{{color:var(--muted);font-size:13px;border-top:0}}td pre{{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;margin:0;max-width:420px}}td ul{{margin:0;padding-left:18px}}.status{{font-size:12px;font-weight:700;border-radius:99px;padding:4px 9px}}.passed{{color:#176b45;background:#e8f7ef}}.failed{{color:#a92e38;background:#fff0f1}}.muted{{color:var(--muted)}}
footer{{color:var(--muted);font-size:12px;padding:12px 2px}}@media(max-width:640px){{main{{padding:16px 12px 32px}}header{{padding:22px 20px}}section{{padding:15px}}.metrics{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
@media print{{body{{background:white}}main{{max-width:none;padding:0}}header{{background:#28345b!important;print-color-adjust:exact}}section{{box-shadow:none;break-inside:avoid}}}}
</style>
</head>
<body><main>
<header><h1>{safe_title}</h1><p>PromptBench Lite · deterministic evaluation results</p></header>
<section><h2>Summary</h2>
<div class="metrics">
<div class="metric"><span>Test cases</span><strong>{summary["total"]}</strong></div>
<div class="metric"><span>Passed</span><strong>{summary["passed"]}</strong></div>
<div class="metric"><span>Failed</span><strong>{summary["failed"]}</strong></div>
<div class="metric"><span>Pass rate</span><strong>{rate:.0%}</strong><div class="track" role="img" aria-label="Pass rate {rate:.0%}"><span></span></div></div>
</div>
{"<ul class='metadata'>" + metadata_items + "</ul>" if metadata_items else ""}
</section>
<section><h2>Test case details</h2><div class="table-wrap"><table>
<thead><tr><th scope="col">Test case</th><th scope="col">Status</th><th scope="col">Failed checks</th><th scope="col">Response</th></tr></thead>
<tbody>{rows_html}</tbody></table></div></section>
<footer>Generated by PromptBench Lite. Passing configured checks does not prove factual accuracy.</footer>
</main></body></html>"""
