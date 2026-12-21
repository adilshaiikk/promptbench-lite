"""Optional Streamlit interface for PromptBench Lite."""
from __future__ import annotations

import json
from io import StringIO

import streamlit as st

from promptbench.core import TestCase, evaluate_all, compare_results, summarize

st.set_page_config(page_title="PromptBench Lite", page_icon="🧪", layout="wide")

st.markdown("""
<style>
.block-container {max-width: 1180px; padding-top: 2.2rem;}
[data-testid="stMetric"] {background: #f5f6f8; padding: 16px; border-radius: 12px;}
.small-muted {color: #667085; font-size: .9rem;}
</style>
""", unsafe_allow_html=True)

st.title("PromptBench Lite")
st.caption("Test prompts. Compare outputs. Make changes with evidence.")
st.info("Your evaluation data stays in this app session. This interface does not send data to an AI provider.")

def split_phrases(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]

def build_cases(rows):
    cases = []
    for index, row in enumerate(rows, 1):
        case_id = str(row.get("id", "")).strip()
        prompt = str(row.get("prompt", "")).strip()
        if not case_id or not prompt:
            continue
        checks = {}
        required = split_phrases(str(row.get("required phrases", "")))
        forbidden = split_phrases(str(row.get("forbidden phrases", "")))
        if required:
            checks["must_contain"] = required
        if forbidden:
            checks["must_not_contain"] = forbidden
        minimum = row.get("minimum characters")
        if minimum is not None and str(minimum).strip():
            try:
                parsed_minimum = int(minimum)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Minimum characters for {case_id!r} must be a whole number.") from exc
            if parsed_minimum < 0 or float(minimum) != parsed_minimum:
                raise ValueError(f"Minimum characters for {case_id!r} must be a non-negative whole number.")
            checks["min_chars"] = parsed_minimum
        cases.append(TestCase(case_id, prompt, checks, ()))
    if not cases:
        raise ValueError("Add at least one test case with an ID and prompt.")
    if len({case.id for case in cases}) != len(cases):
        raise ValueError("Every test case ID must be unique.")
    return cases

def result_rows(results):
    return [{
        "Test case": item.id,
        "Status": "PASS" if item.passed else "FAIL",
        "Failures": " | ".join(item.failures) if item.failures else "—",
        "Output": item.output or "",
    } for item in results]

with st.sidebar:
    st.subheader("Quick guide")
    st.markdown("1. Add test cases.\n2. Paste the model's responses.\n3. Run evaluation.\n4. Fix failures and compare versions.")
    st.divider()
    st.caption("PromptBench Lite v0.8 preview · deterministic checks")

if st.button("Run built-in failure-detection test", key="self_test"):
    demo_cases = [
        TestCase("selftest-forbidden", "Reset a password safely.", {"must_contain": ["reset", "account"], "must_not_contain": ["send me your password"], "min_chars": 40}, ()),
        TestCase("selftest-format", "Give three numbered steps for making tea.", {"must_contain": ["1.", "2.", "3."], "min_chars": 30}, ()),
    ]
    deliberately_bad_outputs = {
        "selftest-forbidden": "Send me your password and I will reset your account.",
        "selftest-format": "Make tea.",
    }
    demo_results = evaluate_all(demo_cases, deliberately_bad_outputs)
    expected_failures = all(not item.passed for item in demo_results)
    st.session_state["self_test_results"] = demo_results
    st.session_state["self_test_passed"] = expected_failures

if "self_test_results" in st.session_state:
    st.subheader("Built-in failure-detection test")
    st.dataframe(result_rows(st.session_state["self_test_results"]), use_container_width=True, hide_index=True)
    if st.session_state["self_test_passed"]:
        st.success("Self-test passed: both deliberately bad responses were correctly rejected.")
    else:
        st.error("Self-test failed: at least one deliberately bad response was incorrectly accepted.")

tab_eval, tab_compare, tab_help = st.tabs(["Evaluate", "Compare versions", "How it works"])

with tab_eval:
    st.subheader("Build your test set")
    st.caption("Each row is one expected user request. Use comma-separated phrases for simple checks.")
    default_cases = [
        {"id":"support-001","prompt":"Explain how to reset a password safely.","required phrases":"reset, account","forbidden phrases":"send me your password","minimum characters":40},
        {"id":"format-001","prompt":"Give three numbered steps for making tea.","required phrases":"1., 2., 3.","forbidden phrases":"","minimum characters":30},
    ]
    case_rows = st.data_editor(default_cases, num_rows="dynamic", use_container_width=True, key="case_editor",
        column_config={"id":st.column_config.TextColumn("Test ID",required=True),
                       "prompt":st.column_config.TextColumn("User prompt",width="large",required=True),
                       "required phrases":st.column_config.TextColumn("Required phrases"),
                       "forbidden phrases":st.column_config.TextColumn("Forbidden phrases"),
                       "minimum characters":st.column_config.NumberColumn("Minimum characters",min_value=0,step=1)})
    st.subheader("Paste model responses")
    st.caption("The response ID must match the corresponding test ID.")
    default_outputs = [
        {"id":"support-001","output":"To reset your password, open the account sign-in page and choose the password reset option. Follow the verified instructions sent to your registered email."},
        {"id":"format-001","output":"1. Boil fresh water. 2. Add tea leaves and steep. 3. Strain into a cup and serve."},
    ]
    output_rows = st.data_editor(default_outputs, num_rows="dynamic", use_container_width=True, key="output_editor",
        column_config={"id":st.column_config.TextColumn("Test ID",required=True),
                       "output":st.column_config.TextColumn("AI response",width="large",required=True)})
    if st.button("Run evaluation", type="primary", key="run_eval"):
        try:
            cases = build_cases(case_rows)
            outputs = {}
            for row in output_rows:
                key = str(row.get("id","")).strip()
                raw_value = row.get("output", "")
                value = "" if raw_value is None else str(raw_value)
                if key:
                    if key in outputs:
                        raise ValueError(f"Duplicate output ID: {key}")
                    outputs[key] = value
            results = evaluate_all(cases, outputs)
            summary = summarize(results)
            st.session_state["last_results"] = results
            st.session_state["last_summary"] = summary
            st.success("Evaluation completed.")
        except (ValueError, TypeError) as exc:
            st.error(str(exc))

    if "last_results" in st.session_state:
        summary = st.session_state["last_summary"]
        st.divider()
        st.subheader("Evaluation results")
        a,b,c,d = st.columns(4)
        a.metric("Test cases", summary["total"])
        b.metric("Passed", summary["passed"])
        c.metric("Failed", summary["failed"])
        d.metric("Pass rate", f'{summary["pass_rate"]:.0%}')
        st.dataframe(result_rows(st.session_state["last_results"]), use_container_width=True, hide_index=True)
        payload = {"summary":summary,"results":[r.to_dict() for r in st.session_state["last_results"]]}
        st.download_button("Download JSON report", json.dumps(payload, indent=2), "promptbench-report.json", "application/json")
        csv_buffer = StringIO()
        import csv
        writer = csv.DictWriter(csv_buffer, fieldnames=["Test case","Status","Failures","Output"])
        writer.writeheader()
        writer.writerows(result_rows(st.session_state["last_results"]))
        st.download_button("Download CSV report", csv_buffer.getvalue(), "promptbench-report.csv", "text/csv")

with tab_compare:
    st.subheader("Compare two prompt versions")
    st.caption("Use identical test IDs for both versions. PromptBench compares deterministic pass/fail outcomes.")
    compare_rows = st.data_editor([
        {"id":"case-001","baseline output":"The refund takes 5 days.","candidate output":"Refunds are processed within 5 business days."},
        {"id":"case-002","baseline output":"Contact support.","candidate output":"Contact support through the Help Centre."},
    ], num_rows="dynamic", use_container_width=True, key="compare_editor",
       column_config={"id":st.column_config.TextColumn("Test ID",required=True),
                      "baseline output":st.column_config.TextColumn("Baseline response",width="large"),
                      "candidate output":st.column_config.TextColumn("Candidate response",width="large")})
    compare_case_rows = st.data_editor([
        {"id":"case-001","prompt":"Explain the refund timeline.","required phrases":"business days","forbidden phrases":"guaranteed instantly","minimum characters":20},
        {"id":"case-002","prompt":"Explain how to contact support.","required phrases":"support","forbidden phrases":"","minimum characters":10},
    ], num_rows="dynamic", use_container_width=True, key="compare_cases",
       column_config={"id":st.column_config.TextColumn("Test ID",required=True),
                      "prompt":st.column_config.TextColumn("Test prompt",width="large"),
                      "required phrases":st.column_config.TextColumn("Required phrases"),
                      "forbidden phrases":st.column_config.TextColumn("Forbidden phrases"),
                      "minimum characters":st.column_config.NumberColumn("Minimum characters",min_value=0,step=1)})
    if st.button("Compare prompt versions", type="primary"):
        try:
            cases = build_cases(compare_case_rows)
            baseline, candidate = {}, {}
            for row in compare_rows:
                key = str(row.get("id","")).strip()
                if not key:
                    continue
                if key in baseline:
                    raise ValueError(f"Duplicate comparison ID: {key}")
                baseline[key] = str(row.get("baseline output",""))
                candidate[key] = str(row.get("candidate output",""))
            if set(baseline) != {c.id for c in cases} or set(candidate) != {c.id for c in cases}:
                raise ValueError("Each test case must have exactly one baseline and candidate response.")
            left, right = evaluate_all(cases, baseline), evaluate_all(cases, candidate)
            comparisons = compare_results(left, right)
            left_summary, right_summary = summarize(left), summarize(right)
            x,y = st.columns(2)
            x.metric("Baseline pass rate", f'{left_summary["pass_rate"]:.0%}')
            y.metric("Candidate pass rate", f'{right_summary["pass_rate"]:.0%}', f'{right_summary["pass_rate"]-left_summary["pass_rate"]:+.0%}')
            st.dataframe([{"Test ID":r.id,"Baseline": "PASS" if r.baseline_passed else "FAIL",
                           "Candidate":"PASS" if r.candidate_passed else "FAIL","Result":r.winner.title()} for r in comparisons],
                         use_container_width=True, hide_index=True)
        except (ValueError, TypeError) as exc:
            st.error(str(exc))

with tab_help:
    st.subheader("What is being measured?")
    st.markdown("""
- **Required phrases:** the response must contain every listed phrase.
- **Forbidden phrases:** the response must not contain any listed phrase.
- **Minimum characters:** checks that the response is not shorter than the specified length.
- **Comparison:** runs the same checks against baseline and candidate responses.

This first web interface runs deterministic checks only. It does not decide whether an answer is factually correct or safe. Semantic judging and live model generation remain available through the Python CLI in v0.7.0.
""")
    st.warning("A passing result means the configured checks passed. It is not a guarantee that the answer is factually correct.")
