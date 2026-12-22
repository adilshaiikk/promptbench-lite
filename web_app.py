"""Optional Streamlit interface for PromptBench Lite."""
from __future__ import annotations

import csv
import json
import os
from io import StringIO

import altair as alt
import streamlit as st

from promptbench.core import TestCase, evaluate_all, compare_results, summarize
from promptbench.providers import ProviderError, generate_outputs
from promptbench.workspace import WorkspaceStore
from promptbench.web_import import assess_output_coverage, output_coverage_messages, parse_case_upload, parse_output_upload
from promptbench.web_analytics import filter_results, summarize_failure_reasons
from promptbench.web_reports import build_html_report

st.set_page_config(page_title="PromptBench Lite", page_icon="🧪", layout="wide")

st.title("PromptBench Lite")  # Retained for accessibility and the Streamlit smoke test.

st.markdown("""
<style>
/* Keep the semantic page title available to assistive technology without duplicating the visual hero. */
div[data-testid="stHeading"]:has(h1) { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0,0,0,0); white-space:nowrap; border:0; }
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
:root { --ink:#172033; --muted:#667085; --line:#e7eaf1; --accent:#6657e8; --accent2:#8b7cf6; }
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; color:var(--ink); }
.stApp { background:linear-gradient(180deg,#f7f8fc 0%,#f4f6fb 38%,#f8f9fc 100%); }
.block-container {max-width:1440px; padding:2.1rem 2.8rem 4rem; }
[data-testid="stHeader"] {background:transparent;}
[data-testid="stSidebar"] {background:#11182a; border-right:1px solid #202a40;}
[data-testid="stSidebar"] * {color:#e9edf7 !important;}
[data-testid="stSidebar"] [data-testid="stTextInput"] input {background:#202a40;border:1px solid #35415b;color:#fff;}
[data-testid="stSidebar"] [data-testid="stButton"] button {background:#6657e8;border:0;color:white;}
.hero {background:linear-gradient(115deg,#171f35 0%,#28345b 58%,#5144a9 100%); border-radius:22px; padding:30px 34px; margin:0 0 24px; color:white; box-shadow:0 16px 40px rgba(31,42,77,.16); position:relative; overflow:hidden;}
.hero:after {content:'';position:absolute;width:270px;height:270px;border:1px solid rgba(255,255,255,.13);border-radius:50%;right:-65px;top:-120px;box-shadow:0 0 0 28px rgba(255,255,255,.035),0 0 0 58px rgba(255,255,255,.025);}
.hero-kicker {font-size:11px;letter-spacing:2px;text-transform:uppercase;color:#b9b4ff;font-weight:700;margin-bottom:10px;}
.hero h1 {font-family:'Space Grotesk',sans-serif;font-size:34px;line-height:1.1;color:white;margin:0 0 9px;font-weight:700;}
.hero p {font-size:14px;color:#d3d8e8;margin:0;max-width:620px;}
.hero-pill {display:inline-block;margin-top:19px;border:1px solid rgba(255,255,255,.22);background:rgba(255,255,255,.09);border-radius:99px;padding:6px 11px;font-size:11px;color:#f3f2ff;}
h2,h3 {font-family:'Space Grotesk',sans-serif;color:#1c2540 !important;letter-spacing:-.35px;}
[data-testid="stTabs"] [role="tablist"] {gap:8px;border-bottom:1px solid var(--line);padding-bottom:8px;}
[data-testid="stTabs"] button[role="tab"] {border:1px solid transparent;border-radius:10px;padding:10px 16px;color:#5e6880;font-weight:600;background:transparent;}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {background:#eceaff;color:#4e40c5;border-color:#dedaff;}
[data-testid="stMetric"] {background:white;border:1px solid var(--line);padding:17px 19px;border-radius:15px;box-shadow:0 3px 12px rgba(30,42,75,.035);}
[data-testid="stMetricLabel"] {color:#69748b;font-weight:600;}
[data-testid="stMetricValue"] {font-family:'Space Grotesk',sans-serif;color:#202a45;}
[data-testid="stDataFrame"],[data-testid="stDataEditor"] {border:1px solid var(--line);border-radius:13px;overflow:hidden;background:white;}
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input,[data-testid="stSelectbox"] > div,[data-testid="stTextArea"] textarea {border-radius:10px;}
[data-testid="stButton"] button,[data-testid="stDownloadButton"] button {border-radius:10px;font-weight:700;min-height:42px;border:1px solid #dfe3ed;}
[data-testid="stButton"] button[kind="primary"] {background:linear-gradient(100deg,#6657e8,#8172f4);border:0;color:white;box-shadow:0 5px 13px rgba(102,87,232,.2);}
[data-testid="stButton"] button:hover,[data-testid="stDownloadButton"] button:hover {border-color:#8172f4;color:#4d40bd;}
[data-testid="stAlert"] {border-radius:12px;}
hr {border-color:var(--line);}
div[data-testid="stExpander"] {border:1px solid var(--line);border-radius:12px;background:white;}
@media(max-width:800px){.block-container{padding:1rem 1rem 3rem}.hero{padding:24px}.hero h1{font-size:28px;}}
</style>
<div class="hero">
  <div class="hero-kicker">Prompt evaluation workspace</div>
  <h1>PromptBench Lite</h1>
  <p>Test model responses against clear criteria. Compare prompt versions. Keep the results that matter.</p>
  <span class="hero-pill">EVALUATE &nbsp;·&nbsp; COMPARE &nbsp;·&nbsp; IMPROVE</span>
</div>
""", unsafe_allow_html=True)

try:
    workspace_store = WorkspaceStore()
    workspace_store_error = None
except (OSError, RuntimeError) as exc:
    workspace_store = None
    workspace_store_error = str(exc)
st.info("Manual evaluation stays in this app session. Live generation sends prompts to the provider you select; review its privacy and billing terms before use.")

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


def _polish_chart(chart, height: int = 200):
    return (
        chart.properties(height=height)
        .configure(background="white")
        .configure_view(fill="white", strokeOpacity=0)
        .configure_axis(
            labelColor="#667085",
            titleColor="#667085",
            gridColor="#edf0f5",
            domainColor="#dfe3ed",
            tickColor="#dfe3ed",
        )
    )


def render_outcome_chart(summary):
    data = [
        {"Outcome": "Passed", "Count": int(summary.get("passed", 0))},
        {"Outcome": "Failed", "Count": int(summary.get("failed", 0))},
    ]
    chart = alt.Chart(alt.Data(values=data)).mark_bar(size=48, cornerRadiusEnd=6).encode(
        x=alt.X("Outcome:N", sort=["Passed", "Failed"], title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Count:Q", title="Test cases", scale=alt.Scale(domain=[0, max(int(summary.get("total", 0)), 1)]),
                axis=alt.Axis(tickMinStep=1)),
        color=alt.Color("Outcome:N", scale=alt.Scale(domain=["Passed", "Failed"], range=["#22a06b", "#dc5b64"]), legend=None),
        tooltip=[alt.Tooltip("Outcome:N"), alt.Tooltip("Count:Q", title="Test cases")],
    )
    st.altair_chart(_polish_chart(chart, 180), use_container_width=True, theme=None)


def render_result_browser(results, key_prefix: str):
    """Render status and ID filters before the case-level results table."""
    status_col, search_col = st.columns([1, 2])
    with status_col:
        status = st.selectbox(
            "Case status",
            ["All cases", "Failed only", "Passed only"],
            key=f"{key_prefix}_status",
        )
    with search_col:
        query = st.text_input(
            "Search test ID",
            placeholder="Type part of a test ID",
            key=f"{key_prefix}_query",
        )
    visible_results = filter_results(results, status, query)
    st.caption(f"Showing {len(visible_results)} of {len(results)} cases.")
    if visible_results:
        st.dataframe(result_rows(visible_results), use_container_width=True, hide_index=True, height=420)
    else:
        st.info("No cases match these filters.")


def render_failure_reasons(results):
    data = summarize_failure_reasons(results)
    if not data:
        return
    st.caption("Failure reasons")
    chart = alt.Chart(alt.Data(values=data)).mark_bar(
        color="#dc5b64", cornerRadiusEnd=5, height=20
    ).encode(
        x=alt.X("Occurrences:Q", title="Failed checks", axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("Failure reason:N", sort="-x", title=None, axis=alt.Axis(labelLimit=320)),
        tooltip=[
            alt.Tooltip("Failure reason:N"),
            alt.Tooltip("Occurrences:Q", title="Failed checks"),
            alt.Tooltip("Affected cases:Q"),
        ],
    )
    st.altair_chart(
        _polish_chart(chart, min(340, max(90, 42 * len(data)))),
        use_container_width=True,
        theme=None,
    )


def render_comparison_chart(baseline_rate: float, candidate_rate: float):
    data = [
        {"Version": "Baseline", "Pass rate": baseline_rate},
        {"Version": "Candidate", "Pass rate": candidate_rate},
    ]
    chart = alt.Chart(alt.Data(values=data)).mark_bar(size=56, cornerRadiusEnd=6).encode(
        x=alt.X("Version:N", sort=["Baseline", "Candidate"], title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Pass rate:Q", title="Pass rate", scale=alt.Scale(domain=[0, 1]),
                axis=alt.Axis(format=".0%", tickCount=5)),
        color=alt.Color("Version:N", scale=alt.Scale(domain=["Baseline", "Candidate"], range=["#8b7cf6", "#6657e8"]), legend=None),
        tooltip=[alt.Tooltip("Version:N"), alt.Tooltip("Pass rate:Q", format=".0%")],
    )
    st.altair_chart(_polish_chart(chart, 220), use_container_width=True, theme=None)


def render_pass_rate_trend(data):
    chart = alt.Chart(alt.Data(values=data)).mark_line(
        color="#6657e8", strokeWidth=3,
        point=alt.OverlayMarkDef(filled=True, color="#6657e8", size=65),
    ).encode(
        x=alt.X("Run:N", title=None, axis=alt.Axis(labelAngle=-20, labelLimit=180)),
        y=alt.Y("Pass rate:Q", title="Pass rate", scale=alt.Scale(domain=[0, 1]),
                axis=alt.Axis(format=".0%", tickCount=5)),
        tooltip=[alt.Tooltip("Run:N"), alt.Tooltip("Pass rate:Q", format=".0%")],
    )
    st.altair_chart(_polish_chart(chart, 200), use_container_width=True, theme=None)

with st.sidebar:
    st.subheader("Quick guide")
    st.markdown("1. Add test cases.\n2. Paste the model's responses.\n3. Run evaluation.\n4. Fix failures and compare versions.")
    st.divider()
    st.subheader("Project workspace")
    if workspace_store is None:
        st.error(f"Workspace storage unavailable: {workspace_store_error}")
    else:
        with st.form("create_workspace_form", clear_on_submit=True):
            new_workspace_name = st.text_input("New project name", max_chars=80)
            create_workspace_clicked = st.form_submit_button("Create project")
        if create_workspace_clicked:
            try:
                created = workspace_store.create_workspace(new_workspace_name)
                st.session_state["selected_workspace_id"] = created["id"]
                st.success(f"Created {created['name']}.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        available_workspaces = workspace_store.list_workspaces()
        if available_workspaces:
            workspace_labels = {item["id"]: item["name"] for item in available_workspaces}
            workspace_ids = list(workspace_labels)
            current_id = st.session_state.get("selected_workspace_id")
            if current_id not in workspace_ids:
                current_id = workspace_ids[0]
            selected_workspace_id = st.selectbox("Active project", workspace_ids, index=workspace_ids.index(current_id), format_func=lambda item: workspace_labels[item], key="active_workspace_picker")
            st.session_state["selected_workspace_id"] = selected_workspace_id
            if st.button("Load saved test cases", key="load_workspace_cases"):
                saved_cases = workspace_store.load_cases(selected_workspace_id)
                if saved_cases:
                    st.session_state["case_editor"] = [{"id": item.id, "prompt": item.prompt, "required phrases": ", ".join(item.checks.get("must_contain", [])), "forbidden phrases": ", ".join(item.checks.get("must_not_contain", [])), "minimum characters": item.checks.get("min_chars")} for item in saved_cases]
                    st.rerun()
                else:
                    st.info("This project has no saved test cases yet.")
            with st.expander("Project backup"):
                backup = workspace_store.export_workspace(selected_workspace_id)
                st.download_button("Download project backup", json.dumps(backup, indent=2, ensure_ascii=False), f"promptbench-{workspace_labels[selected_workspace_id].replace(' ', '-')}-backup.json", "application/json", key="download_project_backup")
                st.caption("Includes test cases and saved evaluation results. Store the file somewhere safe; hosted project storage may reset.")
        else:
            st.caption("Create a project to save test cases and evaluation history.")
        with st.expander("Restore project backup"):
            backup_file = st.file_uploader("Choose a PromptBench backup (.json)", type=["json"], key="project_backup_upload")
            restored_name = st.text_input("Restored project name (optional)", max_chars=80, key="restored_project_name")
            if backup_file is not None and st.button("Restore as new project", key="restore_project_backup"):
                try:
                    payload = json.loads(backup_file.getvalue().decode("utf-8"))
                    restored = workspace_store.import_workspace(payload, restored_name.strip() or None)
                    st.session_state["selected_workspace_id"] = restored["id"]
                    st.success(f"Restored {restored['name']} with its saved test cases and history.")
                    st.rerun()
                except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    st.error(f"Could not restore project: {exc}")
    st.caption("Web app preview · live generation · package release remains v0.7.0")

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
    render_failure_reasons(st.session_state["self_test_results"])
    st.dataframe(result_rows(st.session_state["self_test_results"]), use_container_width=True, hide_index=True)
    if st.session_state["self_test_passed"]:
        st.success("Self-test passed: both deliberately bad responses were correctly rejected.")
    else:
        st.error("Self-test failed: at least one deliberately bad response was incorrectly accepted.")

tab_eval, tab_generate, tab_compare, tab_help = st.tabs(["Evaluate", "Live generation", "Compare versions", "How it works"])

with tab_eval:
    st.subheader("Build your test set")
    st.caption("Each row is one expected user request. Use comma-separated phrases for simple checks.")
    default_cases = [
        {"id":"support-001","prompt":"Explain how to reset a password safely.","required phrases":"reset, account","forbidden phrases":"send me your password","minimum characters":40},
        {"id":"format-001","prompt":"Give three numbered steps for making tea.","required phrases":"1., 2., 3.","forbidden phrases":"","minimum characters":30},
    ]
    st.markdown("#### Import a test set")
    st.caption("Load an existing PromptBench JSON or JSONL dataset, or a CSV with id and prompt columns.")
    st.download_button(
        "Download CSV template",
        "id,prompt,required phrases,forbidden phrases,minimum characters\\ncase-001,Example prompt,expected phrase,forbidden phrase,40\\n",
        "promptbench-test-set-template.csv",
        "text/csv",
        key="download_case_template",
    )
    dataset_file = st.file_uploader("Choose a test set", type=["json", "jsonl", "csv"], key="case_dataset_upload")
    if dataset_file is not None and st.button("Import test cases", key="import_case_dataset"):
        try:
            imported_rows = parse_case_upload(dataset_file.getvalue(), dataset_file.name)
            build_cases(imported_rows)
            st.session_state["case_editor"] = imported_rows
            st.success(f"Imported {len(imported_rows)} test cases. Review them below before evaluation.")
            st.rerun()
        except ValueError as exc:
            st.error(f"Could not import test set: {exc}")
    case_rows = st.data_editor(default_cases, num_rows="dynamic", use_container_width=True, key="case_editor",
        column_config={"id":st.column_config.TextColumn("Test ID",required=True),
                       "prompt":st.column_config.TextColumn("User prompt",width="large",required=True),
                       "required phrases":st.column_config.TextColumn("Required phrases"),
                       "forbidden phrases":st.column_config.TextColumn("Forbidden phrases"),
                       "minimum characters":st.column_config.NumberColumn("Minimum characters",min_value=0,step=1)})
    try:
        export_cases = build_cases(case_rows)
    except ValueError as exc:
        st.warning(f"Fix the test set before exporting: {exc}")
    else:
        json_cases = [{"id": item.id, "prompt": item.prompt, "checks": item.checks} for item in export_cases]
        st.download_button(
            "Export test set as JSON",
            json.dumps(json_cases, indent=2, ensure_ascii=False),
            "promptbench-test-set.json",
            "application/json",
            key="export_cases_json",
        )
        csv_buffer = StringIO()
        writer = csv.DictWriter(
            csv_buffer,
            fieldnames=["id", "prompt", "required phrases", "forbidden phrases", "minimum characters"],
        )
        writer.writeheader()
        for item in export_cases:
            writer.writerow({
                "id": item.id,
                "prompt": item.prompt,
                "required phrases": ", ".join(item.checks.get("must_contain", [])),
                "forbidden phrases": ", ".join(item.checks.get("must_not_contain", [])),
                "minimum characters": item.checks.get("min_chars"),
            })
        st.download_button(
            "Export test set as CSV",
            csv_buffer.getvalue(),
            "promptbench-test-set.csv",
            "text/csv",
            key="export_cases_csv",
        )
    active_workspace_id = st.session_state.get("selected_workspace_id")
    if workspace_store is not None and active_workspace_id:
        if st.button("Save test cases to project", key="save_workspace_cases"):
            try:
                saved_count = workspace_store.save_cases(active_workspace_id, build_cases(case_rows))
                st.success(f"Saved {saved_count} test cases to the project.")
            except ValueError as exc:
                st.error(str(exc))
        with st.expander("Saved evaluation history"):
            history = workspace_store.list_runs(active_workspace_id)
            if history:
                trend = [{"Run": f'{item["run_name"]} · {item["created_at"][:16].replace("T", " ")}', "Pass rate": float(item["summary"].get("pass_rate", 0))} for item in reversed(history)]
                st.caption("Pass rate across saved evaluations")
                render_pass_rate_trend(trend)
                st.dataframe([{"Run": item["run_name"], "Date": item["created_at"], "Pass rate": f'{item["summary"].get("pass_rate", 0):.0%}', "Passed": item["summary"].get("passed", 0), "Failed": item["summary"].get("failed", 0)} for item in history], use_container_width=True, hide_index=True)
                history_labels = {item["id"]: f'{item["run_name"]} · {item["created_at"][:19].replace("T", " ")}' for item in history}
                chosen_run_id = st.selectbox("Open saved evaluation", list(history_labels), format_func=lambda item: history_labels[item], key="saved_run_picker")
                chosen_run = workspace_store.get_run(chosen_run_id)
                if chosen_run:
                    st.caption(" · ".join(part for part in [chosen_run.get("provider"), chosen_run.get("model")] if part) or "Manual evaluation")
                    saved_summary = chosen_run["summary"]
                    x, y, z = st.columns(3)
                    x.metric("Pass rate", f'{saved_summary.get("pass_rate", 0):.0%}')
                    y.metric("Passed", saved_summary.get("passed", 0))
                    z.metric("Failed", saved_summary.get("failed", 0))
                    st.dataframe([{"Test case": item.get("id", ""), "Status": "PASS" if item.get("passed") else "FAIL", "Failures": " | ".join(item.get("failures", [])) or "—", "Output": item.get("output", "")} for item in chosen_run["results"]], use_container_width=True, hide_index=True)
                    st.download_button("Download saved run report", json.dumps({"run_name": chosen_run["run_name"], "created_at": chosen_run["created_at"], "provider": chosen_run.get("provider"), "model": chosen_run.get("model"), "summary": saved_summary, "results": chosen_run["results"]}, indent=2, ensure_ascii=False), f'promptbench-{chosen_run["run_name"].replace(" ", "-")}.json', "application/json", key="download_saved_run")
            else:
                st.caption("No saved runs yet. Run an evaluation and save it below.")
    st.subheader("Paste model responses")
    st.caption("The response ID must match the corresponding test ID.")
    st.markdown("#### Import model outputs")
    st.caption("Load CLI-generated JSON or JSONL outputs, or a CSV with id and output columns.")
    output_file = st.file_uploader("Choose model outputs", type=["json", "jsonl", "csv"], key="output_upload")
    if output_file is not None and st.button("Import model outputs", key="import_model_outputs"):
        try:
            imported_outputs = parse_output_upload(output_file.getvalue(), output_file.name)
            st.session_state["output_editor"] = imported_outputs
            st.success(f"Imported {len(imported_outputs)} model outputs. Review them below before evaluation.")
            st.rerun()
        except ValueError as exc:
            st.error(f"Could not import model outputs: {exc}")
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
            coverage = assess_output_coverage([case.id for case in cases], list(outputs))
            results = evaluate_all(cases, outputs)
            summary = summarize(results)
            st.session_state["last_results"] = results
            st.session_state["last_summary"] = summary
            st.session_state["last_coverage"] = coverage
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
        st.caption("Case outcomes")
        coverage = st.session_state.get("last_coverage", {})
        if coverage:
            st.caption(f'Response coverage: {coverage["matched"]}/{coverage["expected"]} test cases matched.')
            for message in output_coverage_messages(coverage):
                st.warning(message)
        render_outcome_chart(summary)
        render_failure_reasons(st.session_state["last_results"])
        render_result_browser(st.session_state["last_results"], "manual_results")
        payload = {"summary":summary,"response_coverage":st.session_state.get("last_coverage", {}),"results":[r.to_dict() for r in st.session_state["last_results"]]}
        st.download_button("Download JSON report", json.dumps(payload, indent=2), "promptbench-report.json", "application/json")
        csv_buffer = StringIO()
        import csv
        writer = csv.DictWriter(csv_buffer, fieldnames=["Test case","Status","Failures","Output"])
        writer.writeheader()
        writer.writerows(result_rows(st.session_state["last_results"]))
        st.download_button("Download CSV report", csv_buffer.getvalue(), "promptbench-report.csv", "text/csv")
        st.download_button(
            "Download HTML report",
            build_html_report(st.session_state["last_results"]),
            "promptbench-report.html",
            "text/html",
            key="download_manual_html_report",
        )

        if workspace_store is not None and st.session_state.get("selected_workspace_id"):
            manual_run_name = st.text_input("Evaluation name", value="Manual evaluation", key="manual_run_name")
            if st.button("Save this evaluation to project history", key="save_eval_run"):
                try:
                    saved_run = workspace_store.save_run(st.session_state["selected_workspace_id"], manual_run_name, st.session_state["last_results"], summary)
                    st.success(f"Saved evaluation run {saved_run['id'][:8]}.")
                except ValueError as exc:
                    st.error(str(exc))

with tab_generate:
    st.subheader("Generate and evaluate with a live model")
    st.caption("Provider API calls are made directly from this app session. Your API key is not written to reports or repository files.")
    provider = st.selectbox("Provider", ["openai", "anthropic", "gemini"], key="live_provider")
    model_defaults = {
        "openai": "gpt-4.1-mini",
        "anthropic": "claude-3-5-haiku-latest",
        "gemini": "gemini-2.0-flash",
    }
    model = st.text_input("Model", value=model_defaults[provider], key=f"live_model_{provider}")
    key_names = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}
    api_key = st.text_input(f"{provider.title()} API key", type="password", key=f"live_key_{provider}")
    temperature = st.slider("Temperature", min_value=0.0, max_value=2.0, value=0.0, step=0.1, key="live_temperature")
    timeout = st.number_input("Request timeout (seconds)", min_value=5, max_value=180, value=60, step=5, key="live_timeout")
    st.warning("Live generation sends each test prompt to the selected provider and may incur API charges. Do not submit confidential or personal data.")
    if st.button("Generate responses and evaluate", type="primary", key="live_generate"):
        try:
            cases = build_cases(case_rows)
            if not model.strip():
                raise ValueError("Enter a model identifier.")
            if not api_key.strip():
                raise ValueError(f"Enter your {provider.title()} API key.")
            env_name = key_names[provider]
            previous_key = os.environ.get(env_name)
            try:
                os.environ[env_name] = api_key.strip()
                records = generate_outputs(cases, provider, model.strip(), temperature=float(temperature), timeout=float(timeout))
            finally:
                if previous_key is None:
                    os.environ.pop(env_name, None)
                else:
                    os.environ[env_name] = previous_key
            generated_outputs = {record.id: record.output for record in records}
            generated_results = evaluate_all(cases, generated_outputs)
            st.session_state["live_results"] = generated_results
            st.session_state["live_summary"] = summarize(generated_results)
            st.session_state["live_records"] = [record.to_dict() for record in records]
            st.session_state["live_provider_label"] = f"{provider} · {model.strip()}"
        except (ValueError, TypeError, ProviderError, OSError) as exc:
            st.error(str(exc))

    if "live_results" in st.session_state:
        st.subheader("Live generation results")
        st.caption(st.session_state["live_provider_label"])
        summary = st.session_state["live_summary"]
        a, b, d = st.columns(3)
        a.metric("Test cases", summary["total"])
        b.metric("Passed", summary["passed"])
        d.metric("Pass rate", f'{summary["pass_rate"]:.0%}')
        st.caption("Case outcomes")
        render_outcome_chart(summary)
        render_failure_reasons(st.session_state["live_results"])
        render_result_browser(st.session_state["live_results"], "live_results")
        report = {"provider": st.session_state["live_provider_label"], "summary": summary,
                  "results": [item.to_dict() for item in st.session_state["live_results"]],
                  "generation_metrics": st.session_state["live_records"]}
        st.download_button("Download live evaluation report", json.dumps(report, indent=2), "promptbench-live-report.json", "application/json")
        provider, _, model = st.session_state["live_provider_label"].partition(" · ")
        st.download_button(
            "Download live HTML report",
            build_html_report(
                st.session_state["live_results"],
                "PromptBench Lite live evaluation report",
                {"Provider": provider, "Model": model},
            ),
            "promptbench-live-report.html",
            "text/html",
            key="download_live_html_report",
        )

        if workspace_store is not None and st.session_state.get("selected_workspace_id"):
            live_run_name = st.text_input("Evaluation name", value="Live evaluation", key="live_run_name")
            if st.button("Save live evaluation to project history", key="save_live_eval_run"):
                try:
                    provider_name, model_name = st.session_state["live_provider_label"].split(" · ", 1)
                    saved_run = workspace_store.save_run(
                        st.session_state["selected_workspace_id"],
                        live_run_name,
                        st.session_state["live_results"],
                        summary,
                        provider_name,
                        model_name,
                    )
                    st.success(f"Saved live evaluation run {saved_run['id'][:8]}.")
                except (ValueError, TypeError) as exc:
                    st.error(str(exc))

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
            render_comparison_chart(left_summary["pass_rate"], right_summary["pass_rate"])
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

The web interface supports deterministic checks and optional live generation with OpenAI, Anthropic, or Gemini. Live generation sends prompts to the selected provider and may incur charges. It does not decide whether an answer is factually correct or safe. Semantic judging remains available through the Python CLI.
""")
    st.warning("A passing result means the configured checks passed. It is not a guarantee that the answer is factually correct.")