"""Optional Streamlit interface for PromptBench Lite."""
from __future__ import annotations

import csv
import json
import os
from importlib.metadata import PackageNotFoundError, version as pkg_version
from io import StringIO

try:
    import altair as alt
except Exception:  # pragma: no cover - Python 3.14 pandas/altair compatibility guard
    alt = None
import streamlit as st

import promptbench
from promptbench.core import TestCase, evaluate_all, compare_results, sanitize_csv_cell, summarize
from promptbench.providers import ProviderError, generate_outputs
from promptbench.workspace import WorkspaceStore
from promptbench.web_import import assess_output_coverage, output_coverage_messages, parse_case_upload, parse_output_upload
from promptbench.web_analytics import filter_results, summarize_failure_reasons
from promptbench.web_reports import build_html_report

def _package_version() -> str:
    try:
        return pkg_version("promptbench-lite")
    except PackageNotFoundError:
        return promptbench.__version__


st.set_page_config(page_title="PromptBench Lite", page_icon="🧪", layout="wide")

st.title("PromptBench Lite")  # Retained for accessibility and the Streamlit smoke test.

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
:root {
  --pb-ink:#172033; --pb-muted:#667085; --pb-line:#e6eaf1;
  --pb-violet:#6657e8; --pb-violet-dark:#5142d4; --pb-bg:#f5f7fb;
}
html, body, [class*="css"] { font-family:'DM Sans',sans-serif; color:var(--pb-ink); }
.stApp { background:var(--pb-bg); }
.block-container { max-width:1500px; padding:2rem 3rem 4rem; }
[data-testid="stHeader"] { background:rgba(245,247,251,.88); }
[data-testid="stToolbar"] { right:1.25rem; }
div[data-testid="stHeading"]:has(h1) {
  position:absolute; width:1px; height:1px; padding:0; margin:-1px;
  overflow:hidden; clip:rect(0,0,0,0); white-space:nowrap; border:0;
}
.hero {
  background:radial-gradient(circle at 88% 8%,rgba(144,128,255,.34),transparent 25%),
             linear-gradient(118deg,#111a2e 0%,#202c4d 58%,#433b91 100%);
  border:1px solid rgba(255,255,255,.08); border-radius:24px;
  padding:38px 42px; margin:0 0 25px; color:#fff;
  box-shadow:0 18px 48px rgba(22,32,58,.16); position:relative; overflow:hidden;
}
.hero:after {
  content:''; position:absolute; width:310px; height:310px; right:-115px; bottom:-205px;
  border:1px solid rgba(255,255,255,.18); border-radius:50%;
  box-shadow:0 0 0 34px rgba(255,255,255,.035),0 0 0 72px rgba(255,255,255,.025);
}
.hero-kicker { font-size:11px; letter-spacing:2.2px; text-transform:uppercase; color:#c2bbff; font-weight:700; margin-bottom:13px; }
.hero h1 { font-family:'Manrope',sans-serif; font-size:clamp(32px,3.5vw,46px); line-height:1.08; letter-spacing:-1.8px; color:white; margin:0 0 12px; font-weight:800; }
.hero p { font-size:15px; line-height:1.65; color:#d8deed; margin:0; max-width:650px; }
.hero-pill { display:inline-flex; margin-top:22px; border:1px solid rgba(255,255,255,.2); background:rgba(255,255,255,.09); border-radius:99px; padding:7px 12px; font-size:10px; letter-spacing:1px; color:#f4f2ff; font-weight:700; }
h1,h2,h3,h4 { font-family:'Manrope',sans-serif; letter-spacing:-.55px; }
h2,h3,h4 { color:#1b2540 !important; }
h2 { font-size:1.55rem !important; font-weight:800 !important; }
h3 { font-size:1.15rem !important; font-weight:750 !important; }
p,li { line-height:1.58; }
[data-testid="stTabs"] { margin-top:1.1rem; }
[data-testid="stTabs"] [role="tablist"] {
  gap:7px; border-bottom:1px solid var(--pb-line); padding:0 0 10px;
}
[data-testid="stTabs"] button[role="tab"] {
  border:1px solid transparent; border-radius:11px; padding:10px 17px;
  color:#667085; font-weight:700; background:transparent; transition:all .16s ease;
}
[data-testid="stTabs"] button[role="tab"]:hover { background:#eeeffb; color:#4d40bd; }
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
  background:#eceaff; color:#4e40c5; border-color:#dedaff;
  box-shadow:inset 0 -2px 0 #6657e8;
}
[data-testid="stMetric"] {
  background:#fff; border:1px solid var(--pb-line); padding:19px 20px;
  border-radius:16px; box-shadow:0 5px 18px rgba(25,38,68,.045);
}
[data-testid="stMetricLabel"] { color:#778198; font-size:.78rem; font-weight:700; }
[data-testid="stMetricValue"] { font-family:'Manrope',sans-serif; color:#202a45; font-size:1.8rem; font-weight:800; }
[data-testid="stMetricDelta"] { font-weight:700; }
[data-testid="stDataFrame"] table { font-size:.9rem; }
[data-testid="stDataFrame"] th { background:#f7f8fc !important; color:#59647b !important; font-weight:750 !important; }
[data-testid="stDataFrame"] td { color:#26324a; }
[data-testid="stFileUploader"] { border-radius:12px; }
[data-testid="stFileUploader"] section { background:#fff; border:1px dashed #cbd3e1; }
[data-testid="stFileUploader"] section:hover { border-color:#8172f4; }
[data-testid="stTabs"] [data-testid="stVerticalBlock"] { gap:1rem; }
[data-testid="stForm"] { background:#fff; border:1px solid var(--pb-line); border-radius:14px; padding:16px; }
[data-testid="stTextArea"] textarea { line-height:1.55; }
[data-testid="stMarkdownContainer"] a { color:#5b4cda; text-decoration-thickness:1px; text-underline-offset:3px; }
[data-testid="stMarkdownContainer"] a:hover { color:#3e31ae; }
[data-testid="stDataFrame"],[data-testid="stDataEditor"] {
  border:1px solid var(--pb-line); border-radius:14px; overflow:hidden;
  background:#fff; box-shadow:0 3px 14px rgba(25,38,68,.035);
}
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input,
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stTextArea"] textarea,[data-testid="stFileUploader"] section {
  border-radius:10px; border-color:#dce2ec; background:#fff;
}
[data-testid="stTextInput"] input:focus,[data-testid="stTextArea"] textarea:focus {
  border-color:#8172f4; box-shadow:0 0 0 2px rgba(102,87,232,.12);
}
[data-testid="stButton"] button,[data-testid="stDownloadButton"] button,
[data-testid="stFormSubmitButton"] button {
  border-radius:10px; font-weight:700; min-height:42px;
  border:1px solid #dfe4ee; transition:transform .14s ease,box-shadow .14s ease,border-color .14s ease;
}
[data-testid="stButton"] button:hover,[data-testid="stDownloadButton"] button:hover,
[data-testid="stFormSubmitButton"] button:hover {
  border-color:#9a90f5; color:#5142c7; transform:translateY(-1px);
  box-shadow:0 5px 13px rgba(47,57,92,.08);
}
[data-testid="stButton"] button[kind="primary"],
[data-testid="stFormSubmitButton"] button[kind="primary"] {
  background:linear-gradient(105deg,#6252e2,#8172f4); border:0; color:#fff;
  box-shadow:0 6px 15px rgba(102,87,232,.22);
}
[data-testid="stButton"] button[kind="primary"]:hover,
[data-testid="stFormSubmitButton"] button[kind="primary"]:hover { color:#fff; box-shadow:0 8px 19px rgba(102,87,232,.3); }
[data-testid="stAlert"] { border-radius:12px; border:1px solid rgba(100,116,139,.12); }
div[data-testid="stExpander"] { border:1px solid var(--pb-line); border-radius:13px; background:#fff; overflow:hidden; }
div[data-testid="stExpander"] summary { font-weight:700; }
[data-testid="stCaptionContainer"] { color:#7a8499; }
hr { border-color:var(--pb-line); margin:1.6rem 0; }
[data-testid="stSidebar"] {
  background:linear-gradient(180deg,#111a2d 0%,#17223a 100%);
  border-right:1px solid #26334d;
}
[data-testid="stSidebar"] * { color:#e9edf7 !important; }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { color:#aeb9ce !important; }
[data-testid="stSidebar"] [data-testid="stTextInput"] input {
  background:#202d47; border:1px solid #354562; color:#fff;
}
[data-testid="stSidebar"] [data-testid="stSelectbox"] [data-baseweb="select"] > div {
  background:#202d47; border-color:#354562;
}
[data-testid="stSidebar"] [data-testid="stButton"] button,
[data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button {
  background:#6657e8; border:0; color:white; width:100%;
}
[data-testid="stSidebar"] [data-testid="stButton"] button:hover { background:#796af2; color:#fff; }
[data-testid="stSidebar"] hr { border-color:#2b3852; }
[data-testid="stSidebar"] div[data-testid="stExpander"] { background:#1a2740; border-color:#35435e; }
@media (max-width:1000px) { .block-container { padding:1.35rem 1.4rem 3rem; } }
@media (max-width:700px) {
  .block-container { padding:.9rem .85rem 2.5rem; }
  .hero { padding:25px 22px; border-radius:18px; margin-bottom:19px; }
  .hero h1 { font-size:32px; letter-spacing:-1.2px; }
  .hero p { font-size:13px; }
  [data-testid="stTabs"] [role="tablist"] { gap:4px; overflow-x:auto; flex-wrap:nowrap; }
  [data-testid="stTabs"] button[role="tab"] { padding:9px 11px; font-size:12px; white-space:nowrap; }
  [data-testid="stMetric"] { padding:13px; }
  [data-testid="stMetricValue"] { font-size:1.45rem; }
}
@media (prefers-reduced-motion:reduce) { *,*::before,*::after { transition:none !important; animation:none !important; } }
</style>
<div class="hero">
  <div class="hero-kicker">Prompt evaluation workspace</div>
  <h1>PromptBench Lite</h1>
  <p>Test model responses against clear criteria. Compare prompt versions. Keep the results that matter.</p>
  <span class="hero-pill">EVALUATE &nbsp;·&nbsp; COMPARE &nbsp;·&nbsp; IMPROVE</span>
</div>
""", unsafe_allow_html=True)

try:
    if os.environ.get("PROMPTBENCH_LOCAL_WORKSPACE") == "1" or os.environ.get("PROMPTBENCH_DB_PATH"):
        workspace_store = WorkspaceStore()
    else:
        if "_session_workspace_db" not in st.session_state:
            import tempfile
            session_dir = tempfile.mkdtemp(prefix="promptbench-session-")
            st.session_state["_session_workspace_db"] = os.path.join(session_dir, "workspace.db")
        workspace_store = WorkspaceStore(st.session_state["_session_workspace_db"])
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
    if alt is not None:
        try:
            chart = alt.Chart(alt.Data(values=data)).mark_bar(size=48, cornerRadiusEnd=6).encode(
                x=alt.X("Outcome:N", sort=["Passed", "Failed"], title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("Count:Q", title="Test cases", scale=alt.Scale(domain=[0, max(int(summary.get("total", 0)), 1)]),
                        axis=alt.Axis(tickMinStep=1)),
                color=alt.Color("Outcome:N", scale=alt.Scale(domain=["Passed", "Failed"], range=["#22a06b", "#dc5b64"]), legend=None),
                tooltip=[alt.Tooltip("Outcome:N"), alt.Tooltip("Count:Q", title="Test cases")],
            )
            st.altair_chart(_polish_chart(chart, 180), use_container_width=True, theme=None)
            return
        except Exception:
            pass
    try:
        st.bar_chart(data, x="Outcome", y="Count")
    except Exception:
        st.caption(f'Passed: {data[0]["Count"]} · Failed: {data[1]["Count"]}')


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
    if alt is not None:
        try:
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
            return
        except Exception:
            pass
    try:
        st.bar_chart(data, x="Failure reason", y="Occurrences")
    except Exception:
        for row in data:
            st.caption(f'{row["Failure reason"]}: {row["Occurrences"]} failed checks ({row["Affected cases"]} cases)')


def render_comparison_chart(baseline_rate: float, candidate_rate: float):
    data = [
        {"Version": "Baseline", "Pass rate": baseline_rate},
        {"Version": "Candidate", "Pass rate": candidate_rate},
    ]
    if alt is not None:
        try:
            chart = alt.Chart(alt.Data(values=data)).mark_bar(size=56, cornerRadiusEnd=6).encode(
                x=alt.X("Version:N", sort=["Baseline", "Candidate"], title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("Pass rate:Q", title="Pass rate", scale=alt.Scale(domain=[0, 1]),
                        axis=alt.Axis(format=".0%", tickCount=5)),
                color=alt.Color("Version:N", scale=alt.Scale(domain=["Baseline", "Candidate"], range=["#8b7cf6", "#6657e8"]), legend=None),
                tooltip=[alt.Tooltip("Version:N"), alt.Tooltip("Pass rate:Q", format=".0%")],
            )
            st.altair_chart(_polish_chart(chart, 220), use_container_width=True, theme=None)
            return
        except Exception:
            pass
    try:
        st.bar_chart(data, x="Version", y="Pass rate")
    except Exception:
        st.caption(f"Baseline: {baseline_rate:.0%} · Candidate: {candidate_rate:.0%}")


def render_pass_rate_trend(data):
    if alt is not None:
        try:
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
            return
        except Exception:
            pass
    try:
        st.line_chart(data, x="Run", y="Pass rate")
    except Exception:
        for row in data:
            st.caption(f'{row["Run"]}: {row["Pass rate"]:.0%}')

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
    st.caption(f"Web app preview · live generation · package release v{_package_version()}")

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
        "id,prompt,required phrases,forbidden phrases,minimum characters\ncase-001,Example prompt,expected phrase,forbidden phrase,40\n",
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
                "id": sanitize_csv_cell(item.id),
                "prompt": sanitize_csv_cell(item.prompt),
                "required phrases": sanitize_csv_cell(", ".join(item.checks.get("must_contain", []))),
                "forbidden phrases": sanitize_csv_cell(", ".join(item.checks.get("must_not_contain", []))),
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
        writer = csv.DictWriter(csv_buffer, fieldnames=["Test case","Status","Failures","Output"])
        writer.writeheader()
        writer.writerows([
            {key: sanitize_csv_cell(val) for key, val in row.items()}
            for row in result_rows(st.session_state["last_results"])
        ])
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
        "gemini": "gemini-2.5-flash",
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
            records = generate_outputs(
                cases,
                provider,
                model.strip(),
                temperature=float(temperature),
                timeout=float(timeout),
                api_key=api_key.strip(),
            )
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