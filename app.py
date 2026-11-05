import html
import json
import os
import re
import time
from datetime import datetime

import duckdb
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cost_model import estimate_cost, GATE_MIN_COST
from failure_injectors import (inject_schema_drift, inject_null_spike, inject_type_mismatch,
                               inject_volume_drop, inject_categorical_inconsistency, revert_table)
from load_data import DB_PATH, TABLES

st.set_page_config(page_title="Agentic DataOps", layout="wide")

RUNS_PATH = "live_runs.jsonl"
HUMAN_MIN_ASSUMED = 5
BOOLS = ["agent_detected", "ge_detected", "action_correct", "resolved", "exact_restore",
         "policy_ok", "resolved_all", "applied_wrong"]
ORDER = ["SCHEMA DRIFT", "NULL SPIKE", "TYPE MISMATCH", "VOLUME DROP", "CATEGORICAL INCONSISTENCY"]

FAILURES = {
    "Schema drift": ("SCHEMA DRIFT", "customers"),
    "Null spike": ("NULL SPIKE", "payments"),
    "Type mismatch": ("TYPE MISMATCH", "order_items"),
    "Volume drop": ("VOLUME DROP", "orders"),
    "Categorical inconsistency": ("CATEGORICAL INCONSISTENCY", "products"),
}
INJECTORS = {
    "SCHEMA DRIFT": inject_schema_drift,
    "NULL SPIKE": inject_null_spike,
    "TYPE MISMATCH": inject_type_mismatch,
    "VOLUME DROP": inject_volume_drop,
    "CATEGORICAL INCONSISTENCY": inject_categorical_inconsistency,
}

CSS = """
<style>
[data-testid="stSidebar"] {background:#1E2761;}
[data-testid="stSidebar"] * {color:#E8ECFB !important;}
[data-testid="stSidebar"] a[aria-current="page"] {background:#02C39A !important;}
[data-testid="stSidebar"] a[aria-current="page"] * {color:#042C2A !important;}
[data-testid="stAppDeployButton"], .stAppDeployButton {display:none;}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:4px 0 16px;}
.kpi{border:1px solid rgba(128,128,128,.25);background:rgba(128,128,128,.07);border-radius:12px;padding:14px 16px;}
.kpi .l{font-size:.8rem;opacity:.75;}
.kpi .v{font-size:1.9rem;font-weight:600;line-height:1.2;}
.kpi .n{font-size:.78rem;opacity:.85;margin-top:2px;}
.chip{display:inline-block;font-size:.78rem;padding:2px 10px;border-radius:999px;border:1px solid rgba(128,128,128,.3);margin:2px 2px 2px 0;}
.chip.ok{background:rgba(2,195,154,.18);}
.chip.bad{background:rgba(226,75,74,.18);}
.chip.warn{background:rgba(239,159,39,.22);}
.hdr{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;}
.hdr h2{margin:0;padding:0;font-size:1.5rem;}
.step{display:flex;gap:10px;margin:9px 0;align-items:flex-start;font-size:.92rem;}
.dot{min-width:22px;height:22px;border-radius:50%;background:#02C39A;color:#042C2A;font-size:.75rem;font-weight:600;display:flex;align-items:center;justify-content:center;}
@media (max-width:640px){.kpi .v{font-size:1.5rem;}.hdr h2{font-size:1.25rem;}}
</style>
"""


@st.cache_resource(show_spinner="Loading the agent (first load takes a few seconds)...")
def load_agent():
    import agent
    return agent


@st.cache_resource(show_spinner=False)
def load_ge():
    import baseline_ge
    return baseline_ge


@st.cache_data(show_spinner=False)
def _health(version):
    from detectors import run_health_checks
    try:
        return run_health_checks(), ""
    except Exception as e:
        return [], str(e)


def bump_version():
    st.session_state["db_version"] = st.session_state.get("db_version", 0) + 1


def health_chip():
    issues, err = _health(st.session_state.get("db_version", 0))
    if err:
        return '<span class="chip warn">Run baseline.py first</span>'
    if not issues:
        return '<span class="chip ok">All tables healthy</span>'
    return f'<span class="chip bad">{len(issues)} issue(s) need attention</span>'


def header(title):
    st.markdown(f'<div class="hdr"><h2>{title}</h2>{health_chip()}</div>', unsafe_allow_html=True)


def kpi(label, value, note, chip=None):
    c = f' <span class="chip {chip[0]}">{chip[1]}</span>' if chip else ""
    return f'<div class="kpi"><div class="l">{label}</div><div class="v">{value}</div><div class="n">{note}{c}</div></div>'


def clean_text(s):
    return re.sub(r"\s+", " ", re.sub(r"[`*]", "", s)).strip()


@st.cache_data(show_spinner=False)
def _load_csv(path, mtime):
    df = pd.read_csv(path)
    if "error" in df.columns:
        df = df[df["error"].isna()].copy()
    for c in BOOLS:
        if c in df.columns:
            df[c] = df[c].astype(str).map({"True": 1.0, "False": 0.0})
    return df


def results(path):
    if not os.path.exists(path):
        return None
    return _load_csv(path, os.path.getmtime(path))


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return c - h, c + h


def read_runs(limit=8):
    if not os.path.exists(RUNS_PATH):
        return pd.DataFrame()
    with open(RUNS_PATH) as f:
        rows = [json.loads(line) for line in f if line.strip()]
    return pd.DataFrame(rows[-limit:][::-1])


def table_counts():
    con = duckdb.connect(DB_PATH, read_only=True)
    out = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    con.close()
    return out


def page_overview():
    header("Overview")
    off = results("results_gate_off.csv")
    if off is None:
        st.info("Run benchmark.py to create results_gate_off.csv. The summary cards use those results.")
    else:
        resolved = off["resolved"].mean() * 100
        false_alarm = (off["agent_fp"] > 0).mean() * 100
        secs = off["agent_mttr_sec"].mean()
        exact = off["exact_restore"].mean() * 100
        null_exact = off[off["failure"] == "NULL SPIKE"]["exact_restore"].mean() * 100
        cards = [
            kpi("Verified resolved", f"{resolved:.0f}%", "Target above 85%",
                ("ok", "Met") if resolved > 85 else ("warn", "Below target")),
            kpi("False alarms", f"{false_alarm:.0f}%", "Target below 10%",
                ("ok", "Met") if false_alarm < 10 else ("warn", "Above target")),
            kpi("Time to fix", f"{secs:.1f} s", f"Alert-only: {HUMAN_MIN_ASSUMED} min assumed"),
            kpi("Exact data restore", f"{exact:.0f}%", f"Null spikes {null_exact:.0f}%",
                ("warn", "Median fill") if null_exact < 100 else None),
        ]
        st.markdown('<div class="kpis">' + "".join(cards) + "</div>", unsafe_allow_html=True)

    issues, _ = _health(st.session_state.get("db_version", 0))
    bad_tables = {i["table"] for i in issues}
    st.markdown("**Pipeline tables**")
    try:
        counts = table_counts()
        chips = "".join(
            f'<span class="chip {"bad" if t in bad_tables else "ok"}">{t} · {n:,} rows</span>'
            for t, n in counts.items())
        st.markdown(chips, unsafe_allow_html=True)
    except Exception:
        st.caption("Could not read the database. Another script may be using it, or load_data.py has not been run.")

    st.markdown("**Recent agent runs**")
    runs = read_runs()
    if runs.empty:
        st.caption("Nothing yet. Use the Live demo page and runs will appear here.")
    else:
        runs = runs.rename(columns={"time": "Time", "table": "Table", "failure": "Failure", "action": "Action",
                                    "result": "Result", "seconds": "Seconds", "cost_usd": "Cost ($)"})
        st.dataframe(runs, hide_index=True)

    if off is not None:
        hard = results("results_hard.csv")
        st.markdown("**Agent vs Great Expectations**")
        cmp_rows = [
            ("Detection", f"{off['agent_detected'].mean() * 100:.0f}%", f"{off['ge_detected'].mean() * 100:.0f}%"),
            ("False alarms (healthy checks flagged)", f"{(off['agent_fp'] > 0).mean() * 100:.0f}%",
             f"{(off['ge_fp'] > 0).mean() * 100:.0f}%"),
            ("Auto-resolved", f"{off['resolved'].mean() * 100:.0f}%", "0% (alerts only)"),
        ]
        if hard is not None:
            cmp_rows.append(("Hard cases handled correctly (after fix)",
                             f"{int(hard['policy_ok'].sum())}/{len(hard)}", "alerts only"))
        st.dataframe(pd.DataFrame(cmp_rows, columns=["", "Agent", "Great Expectations"]), hide_index=True)


def reset_pipeline():
    for t in TABLES:
        revert_table(t)
    bump_version()


def run_demo(choice, gate_on):
    failure, table = FAILURES[choice]
    agent = load_agent()
    ge = load_ge()
    agent.DAILY_BUDGET = st.session_state.get("budget_value", 33)

    revert_table(table)
    INJECTORS[failure]()

    t0 = time.time()
    ge_types = sorted({f["type"] for f in ge.run_ge_checks()})
    ge_sec = time.time() - t0

    t0 = time.time()
    out = agent.app.invoke({"issues": [], "records": [], "gate_enabled": gate_on})
    sec = time.time() - t0

    rec = next((r for r in out["records"] if r["issue"]["type"] == failure), None)
    if rec is None:
        label = "Not detected"
    elif rec["gate"] == "DEFERRED":
        label = "Deferred"
    elif rec["resolved"]:
        label = "Resolved"
    elif rec["status"] == "ESCALATED":
        label = "Escalated"
    else:
        label = "Unresolved"

    run = {"choice": choice, "table": table, "label": label, "sec": sec, "ge_types": ge_types,
           "ge_sec": ge_sec, "rec": rec}
    entry = {"time": datetime.now().strftime("%H:%M:%S"), "table": table, "failure": choice,
             "action": rec["action"] if rec else "none", "result": label, "seconds": round(sec, 1),
             "cost_usd": round(rec["est_cost"], 2) if rec and rec["status"] == "APPLIED" else 0.0}
    with open(RUNS_PATH, "a") as f:
        f.write(json.dumps(entry) + "\n")
    bump_version()
    return run


def step(n, text):
    return f'<div class="step"><div class="dot">{n}</div><div>{text}</div></div>'


def show_run(run):
    if not run:
        st.caption("Pick a failure and press Inject and run agent.")
        return
    rec = run["rec"]
    cls = {"Resolved": "ok", "Deferred": "warn", "Escalated": "warn"}.get(run["label"], "bad")
    cost = rec["est_cost"] if rec and rec["status"] == "APPLIED" else 0.0
    st.markdown(
        f'<span class="chip {cls}">{run["label"]}</span> '
        f'<span class="chip">Time {run["sec"]:.1f} s</span> '
        f'<span class="chip">Cost ${cost:.2f}</span>', unsafe_allow_html=True)

    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            st.markdown("**Agent trace**")
            if rec is None:
                st.warning("The agent did not detect this failure.")
            else:
                full = clean_text(re.sub(r"ACTION\W+\w+.*$", "", rec["diagnosis"], flags=re.I | re.S))
                sentences = re.split(r"(?<=[.!?])\s+", full)
                short = " ".join(sentences[:2])
                steps = [
                    f"Detected: {html.escape(rec['issue']['message'])}",
                    "Retrieved 3 similar fix patterns from the knowledge base",
                    f"Diagnosis: {html.escape(short)}",
                    f"Action chosen: <code>{rec['action']}</code>, est. ${rec['est_cost']:.2f}, gate {rec['gate'].lower()}",
                    f"Result: {rec['status'].lower()}. {html.escape(rec['detail'])}",
                    f"Verified resolved: {'yes' if rec['resolved'] else 'no'}",
                ]
                st.markdown("".join(step(i + 1, s) for i, s in enumerate(steps)), unsafe_allow_html=True)
                if len(sentences) > 2:
                    with st.expander("Full diagnosis"):
                        st.write(full)
    with right:
        with st.container(border=True):
            st.markdown("**Great Expectations baseline**")
            if run["ge_types"]:
                flagged = ", ".join(t.lower() for t in run["ge_types"])
                st.markdown(f"Flagged {flagged} in {run['ge_sec']:.1f} s")
            else:
                st.markdown("Did not flag anything.")
            st.markdown('<span class="chip bad">Alert only</span>', unsafe_allow_html=True)
            st.caption("No diagnosis and no fix. Time to resolve depends on a person: "
                       "assumed 1, 5 or 15 minutes.")
    if run["label"] in ("Deferred", "Escalated", "Unresolved", "Not detected"):
        st.warning(f"The {run['table']} table was left in its broken state. Press Reset pipeline to restore it.")


def page_live():
    header("Live demo")
    budget = st.session_state.get("budget_value", 33)
    with st.container(border=True):
        c1, c2 = st.columns([5, 2])
        with c1:
            choice = st.radio("Inject a failure", list(FAILURES), horizontal=True)
        with c2:
            gate_on = st.toggle(f"Cost gate (${budget}/day)", value=True)
        b1, b2, _ = st.columns([1.4, 1.4, 6], gap="small")
        run_clicked = b1.button("Inject and run agent", type="primary")
        reset_clicked = b2.button("Reset pipeline")

    if reset_clicked:
        with st.spinner("Restoring all tables from source..."):
            reset_pipeline()
        st.session_state.pop("last_run", None)
        st.rerun()
    if run_clicked:
        with st.spinner("Injecting the failure and running the agent..."):
            st.session_state["last_run"] = run_demo(choice, gate_on)
        st.rerun()
    show_run(st.session_state.get("last_run"))


@st.cache_data(show_spinner="Fitting the forecast models...")
def get_forecast():
    from forecast import forecast_next
    return forecast_next(7)


@st.cache_data(show_spinner="Evaluating the forecast models...")
def get_mape():
    from forecast import evaluate
    return evaluate()


def page_cost():
    header("Cost and FinOps")
    budget = st.slider("Daily budget (USD)", 28, 40, st.session_state.get("budget_value", 33))
    st.session_state["budget_value"] = budget

    fc = get_forecast()
    C = estimate_cost("reingest_table", "orders")
    f = fc["forecast"].astype(float).tolist()
    days = pd.to_datetime(fc["ds"]).dt.strftime("%b %d").tolist()
    approved = [x + C <= budget for x in f]

    fig = go.Figure()
    fig.add_bar(x=days, y=f, name="Forecast spend", marker_color="#028090",
                hovertemplate="%{x}<br>Forecast $%{y:.2f}<extra></extra>")
    fig.add_bar(x=days, y=[C if a else 0 for a in approved], name="Reingest approved", marker_color="#02C39A",
                customdata=[x + C for x in f],
                hovertemplate="%{x}<br>With reingest $%{customdata:.2f}, approved<extra></extra>")
    fig.add_bar(x=days, y=[0 if a else C for a in approved], name="Reingest deferred", marker_color="#E24B4A",
                customdata=[x + C for x in f],
                hovertemplate="%{x}<br>With reingest $%{customdata:.2f}, over budget<extra></extra>")
    fig.add_hline(y=budget, line_dash="dash", line_color="#E24B4A",
                  annotation_text=f"Budget ${budget}", annotation_position="top left")
    fig.update_layout(barmode="stack", yaxis_title="USD per day", height=380,
                      margin=dict(l=10, r=10, t=30, b=10),
                      legend=dict(orientation="h", y=-0.15))
    fig.update_yaxes(range=[0, max(40, budget + 5)])
    st.plotly_chart(fig)
    st.caption(f"Reingest approved on {sum(approved)} of 7 days. A deferred repair stays unresolved "
               "until there is budget headroom. Spend history and costs are simulated.")

    left, right = st.columns(2)
    with left:
        st.markdown("**Forecast error (MAPE, target below 12%)**")
        res = get_mape()
        st.dataframe(pd.DataFrame({"Model": [k.capitalize() for k in res],
                                   "MAPE %": [round(v, 2) for v in res.values()]}), hide_index=True)
    with right:
        st.markdown("**Action cost per run**")
        rows = [("Rename column", "rename_column_back", "customers"),
                ("Normalize categories", "normalize_categories", "products"),
                ("Impute nulls", "impute_nulls", "payments"),
                ("Cast type back", "cast_type_back", "order_items"),
                ("Reingest table", "reingest_table", "orders")]
        data = [(n, f"${estimate_cost(a, t):.2f}", "Yes" if estimate_cost(a, t) >= GATE_MIN_COST else "No")
                for n, a, t in rows]
        st.dataframe(pd.DataFrame(data, columns=["Action", "Est. cost", "Gated"]), hide_index=True)


def page_bench():
    header("Benchmarks")
    off = results("results_gate_off.csv")
    on = results("results_gate_on.csv")
    if off is None:
        st.info("Run benchmark.py to create the results files.")
        return

    st.markdown(f"**Per-failure results** ({len(off)} randomized trials, cost gate off)")
    g = off.groupby("failure")
    tbl = pd.DataFrame({
        "Trials": g.size(),
        "Agent detected %": g["agent_detected"].mean() * 100,
        "GE detected %": g["ge_detected"].mean() * 100,
        "Action correct %": g["action_correct"].mean() * 100,
        "Resolved %": g["resolved"].mean() * 100,
        "Exact restore %": g["exact_restore"].mean() * 100,
        "Agent time (s)": g["agent_mttr_sec"].mean(),
        "Cost ($)": g["cost_usd"].mean(),
    })
    tbl = tbl.reindex([k for k in ORDER if k in tbl.index])
    tbl.index = tbl.index.str.capitalize()
    tbl.index.name = "Failure"
    st.dataframe(tbl.round(2).reset_index(), hide_index=True)
    k = int(off["action_correct"].sum())
    lo, hi = wilson(k, len(off))
    st.caption(f"Overall action accuracy {k}/{len(off)}, 95% CI {lo:.1%} to {hi:.1%}. "
               "Trials are randomized instances of a few scenario templates on one dataset.")

    st.markdown("**Time to resolve: agent vs alert-only**")
    ge_detect = off["ge_detect_sec"].mean()
    t_rows = [("Agent", f"{off['agent_mttr_sec'].mean():.1f} s", "Measured, all-in")]
    t_rows += [(f"Alert-only, {m} min response", f"{ge_detect + m * 60:.0f} s", "Assumed human response")
               for m in (1, 5, 15)]
    st.dataframe(pd.DataFrame(t_rows, columns=["Setup", "Time", "Basis"]), hide_index=True)

    if on is not None:
        st.markdown("**Cost gate effect**")
        vd = on[on["failure"] == "VOLUME DROP"]
        deferred = int((vd["gate_decision"] == "DEFERRED").sum())
        comp = pd.DataFrame({
            "": ["Resolved", "Remediation spend per trial", "Reingests deferred"],
            "Gate off": [f"{off['resolved'].mean() * 100:.0f}%", f"${off['cost_usd'].mean():.2f}", "0"],
            "Gate on": [f"{on['resolved'].mean() * 100:.0f}%", f"${on['cost_usd'].mean():.2f}",
                        f"{deferred} of {len(vd)}"],
        })
        st.dataframe(comp, hide_index=True)
        st.caption("The gate trades recovery for budget control: deferred repairs stay unresolved. Spend is simulated.")

    after = results("results_hard.csv")
    before = results("results_hard_before_fix.csv")
    if after is not None:
        st.markdown("**Hard cases: before and after the detector fix**")
        a = after.groupby("case")["policy_ok"].mean() == 1.0
        out = pd.DataFrame({"Scenario": [s.capitalize() for s in a.index],
                            "After fix": ["Pass" if v else "Fail" for v in a.values]})
        if before is not None:
            b = before.groupby("case")["policy_ok"].mean() == 1.0
            out.insert(1, "Before fix", ["Pass" if b.get(s, False) else "Fail" for s in a.index])
        st.dataframe(out, hide_index=True)
        st.caption("The detector was improved after the before-fix run, so report both results.")


st.markdown(CSS, unsafe_allow_html=True)
st.sidebar.caption("Olist dataset, 5 tables")
nav = st.navigation([
    st.Page(page_overview, title="Overview", icon=":material/dashboard:", default=True),
    st.Page(page_live, title="Live demo", icon=":material/play_circle:"),
    st.Page(page_cost, title="Cost and FinOps", icon=":material/payments:"),
    st.Page(page_bench, title="Benchmarks", icon=":material/bar_chart:"),
])
nav.run()