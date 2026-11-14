import html
import json
import os
import re
import sys
import time
from datetime import datetime

import duckdb
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from cost_chart import build_chart_html
from cost_model import estimate_cost, GATE_MIN_COST, DAILY_BUDGET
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
NODE_NEXT = {"detect": 3, "plan": 4, "cost_gate": 5, "remediate": 6}

PALETTE = {
    "light": dict(
        page="#F4F6FB",
        pagebg="radial-gradient(900px 420px at 90% -8%, rgba(59,108,255,.16), transparent 62%), radial-gradient(760px 380px at 6% 0%, rgba(125,170,255,.20), transparent 60%), linear-gradient(180deg, #EAF1FF 0%, #F4F6FB 42%)",
        card="#FFFFFF", line="#E6EAF2", text="#0F172A", muted="#64748B",
        accent="#3B6CFF", soft="rgba(59,108,255,.10)",
        ok="#047857", okbg="rgba(16,185,129,.14)", warn="#B45309", warnbg="rgba(245,158,11,.16)",
        bad="#BE123C", badbg="rgba(244,63,94,.12)",
        shadow="0 1px 2px rgba(16,24,40,.04), 0 10px 28px rgba(16,24,40,.06)",
        shadowh="0 2px 4px rgba(16,24,40,.06), 0 16px 36px rgba(16,24,40,.12)",
        side="linear-gradient(180deg,#0F1B4D 0%,#162263 100%)"),
    "dark": dict(
        page="#0B1020",
        pagebg="radial-gradient(900px 420px at 90% -8%, rgba(108,140,255,.22), transparent 62%), radial-gradient(760px 380px at 6% 0%, rgba(70,110,230,.20), transparent 60%), linear-gradient(180deg, #0F1838 0%, #0B1020 42%)",
        card="#131A2E", line="#243050", text="#E6EAF5", muted="#94A3B8",
        accent="#6C8CFF", soft="rgba(108,140,255,.16)",
        ok="#34D399", okbg="rgba(16,185,129,.18)", warn="#FBBF24", warnbg="rgba(245,158,11,.20)",
        bad="#FB7185", badbg="rgba(244,63,94,.20)",
        shadow="0 1px 2px rgba(0,0,0,.40), 0 10px 28px rgba(0,0,0,.35)",
        shadowh="0 2px 4px rgba(0,0,0,.50), 0 16px 36px rgba(0,0,0,.50)",
        side="linear-gradient(180deg,#070B1A 0%,#0C1330 100%)"),
}

STATIC_CSS = """
.stApp {background:var(--pagebg), var(--page) !important; background-attachment:fixed;}
[data-testid="stAppViewContainer"], [data-testid="stMain"] {background:transparent !important;}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif;}
.st-key-themeprobe {position:absolute; width:0; height:0; overflow:hidden; margin:0; padding:0;}
[data-testid="stHeader"] {background:transparent;}
.block-container {padding-top:2.2rem; max-width:1400px;}
footer {display:none;}
[data-testid="stAppDeployButton"], .stAppDeployButton {display:none;}
[data-stale="true"] {opacity:1 !important; transition:none !important;}

[data-testid="stSidebar"] {background:var(--side); border-right:none;}
[data-testid="stSidebar"] * {color:#DDE4FA !important;}
[data-testid="stSidebar"] a {border-radius:10px; transition:background .2s ease, transform .2s ease;}
[data-testid="stSidebar"] a:hover {background:rgba(255,255,255,.08) !important; transform:translateX(2px);}
[data-testid="stSidebar"] a[aria-current="page"] {background:var(--accent) !important; box-shadow:0 6px 16px rgba(59,108,255,.35);}
[data-testid="stSidebar"] a[aria-current="page"] * {color:#FFFFFF !important;}

[class*="st-key-card_"] {background:var(--card); border:1px solid var(--line); border-radius:16px; padding:18px 20px;
  box-shadow:var(--shadow); transition:box-shadow .25s ease; animation:fadeUp .55s cubic-bezier(.2,.7,.2,1) both;}
[class*="st-key-card_"]:hover {box-shadow:var(--shadowh);}
[data-testid="stDataFrame"] {border-radius:12px; overflow:hidden; border:1px solid var(--line);}

button[kind="primary"], [data-testid="stBaseButton-primary"] {background:var(--accent) !important; color:#FFFFFF !important;
  border:none !important; border-radius:10px !important; box-shadow:0 6px 16px rgba(59,108,255,.30);
  transition:transform .15s ease, box-shadow .2s ease, filter .2s ease;}
button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover {transform:translateY(-1px); filter:brightness(1.07);}
button[kind="primary"]:active, [data-testid="stBaseButton-primary"]:active {transform:translateY(0) scale(.98);}
button[kind="secondary"], [data-testid="stBaseButton-secondary"] {border-radius:10px !important; transition:transform .15s ease, box-shadow .2s ease;}
button[kind="secondary"]:hover, [data-testid="stBaseButton-secondary"]:hover {transform:translateY(-1px);}

.hdr {display:flex; justify-content:space-between; align-items:flex-end; gap:12px; flex-wrap:wrap; margin:0 0 18px;}
.ttl {font-size:1.65rem; font-weight:600; letter-spacing:-.02em; line-height:1.2; color:var(--text);}
.sub {color:var(--muted); font-size:.9rem; margin-top:2px;}
.ctitle {font-weight:600; font-size:1rem; color:var(--text);}
.csub {color:var(--muted); font-size:.82rem; margin-bottom:8px;}

.chip {display:inline-flex; align-items:center; gap:6px; font-size:.78rem; font-weight:500; padding:4px 11px;
  border-radius:999px; border:1px solid var(--line); background:var(--card); color:var(--muted); margin:2px 4px 2px 0;}
.chip.ok {background:var(--okbg); color:var(--ok); border-color:transparent;}
.chip.warn {background:var(--warnbg); color:var(--warn); border-color:transparent;}
.chip.bad {background:var(--badbg); color:var(--bad); border-color:transparent;}
.pulse {width:7px; height:7px; border-radius:50%; background:currentColor; position:relative; display:inline-block;}
.pulse::after {content:""; position:absolute; inset:0; border-radius:50%; background:currentColor; animation:ping 1.8s cubic-bezier(0,0,.2,1) infinite;}

.kpis {display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:16px; margin:0 0 18px;}
.kpi {background:var(--card); border:1px solid var(--line); border-radius:16px; padding:16px 18px; box-shadow:var(--shadow);
  transition:transform .25s ease, box-shadow .25s ease; animation:fadeUp .55s cubic-bezier(.2,.7,.2,1) both;}
.kpi:nth-child(2) {animation-delay:.07s;} .kpi:nth-child(3) {animation-delay:.14s;} .kpi:nth-child(4) {animation-delay:.21s;}
.kpi:hover {transform:translateY(-3px); box-shadow:var(--shadowh);}
.kpi .top {display:flex; align-items:center; gap:10px; margin-bottom:10px;}
.ico {width:34px; height:34px; border-radius:10px; background:var(--soft); color:var(--accent); display:flex; align-items:center; justify-content:center;}
.kpi .l {font-size:.82rem; color:var(--muted);}
.kpi .v {font-size:2rem; font-weight:600; letter-spacing:-.02em; line-height:1.15; color:var(--text);}
.kpi .n {font-size:.8rem; color:var(--muted); margin-top:6px; display:flex; align-items:center; gap:6px; flex-wrap:wrap;}
.bar {position:relative; height:6px; border-radius:999px; background:var(--line); margin-top:12px;}
.bar span {display:block; height:100%; width:var(--w); border-radius:999px; background:var(--accent); animation:grow 1s cubic-bezier(.2,.7,.2,1) both;}
.bar span.warnbar {background:#F59E0B;}
.bar i {position:absolute; top:-3px; left:var(--t); width:2px; height:12px; background:var(--muted); border-radius:2px; opacity:.7;}

.steps .step {display:flex; gap:12px; margin:12px 0; align-items:flex-start; font-size:.93rem; color:var(--text);
  animation:fadeUp .45s cubic-bezier(.2,.7,.2,1) both;}
.steps .step:nth-child(1) {animation-delay:.05s;} .steps .step:nth-child(2) {animation-delay:.20s;}
.steps .step:nth-child(3) {animation-delay:.35s;} .steps .step:nth-child(4) {animation-delay:.50s;}
.steps .step:nth-child(5) {animation-delay:.65s;} .steps .step:nth-child(6) {animation-delay:.80s;}
.dot {min-width:24px; height:24px; border-radius:50%; background:var(--soft); color:var(--accent); font-size:.75rem; font-weight:600;
  display:flex; align-items:center; justify-content:center;}

.rp {background:var(--card); border:1px solid var(--line); border-radius:16px; padding:18px 22px; box-shadow:var(--shadow);
  margin:6px 0 12px; animation:fadeUp .4s cubic-bezier(.2,.7,.2,1) both;}
.rp-head {display:flex; align-items:center; gap:16px; margin-bottom:16px;}
.orb {width:38px; height:38px; border-radius:50%; position:relative; flex-shrink:0;
  background:conic-gradient(from 0deg, var(--accent), #8FB0FF, #34D399, var(--accent)); animation:spin 2.4s linear infinite;}
.orb::after {content:""; position:absolute; inset:5px; border-radius:50%; background:var(--card);}
.orb::before {content:""; position:absolute; inset:-6px; border-radius:50%; border:2px solid var(--accent); opacity:.35;
  animation:ping2 1.6s ease-out infinite;}
.rp-bar {height:6px; border-radius:999px; background:var(--line); overflow:hidden; margin:0 0 14px;}
.rp-bar span {display:block; height:100%; width:var(--w); border-radius:999px;
  background:linear-gradient(90deg,var(--accent),#8FB0FF,var(--accent)); background-size:200% 100%;
  animation:shimmer 1.4s linear infinite; transition:width .5s cubic-bezier(.2,.7,.2,1);}
.rp-step {display:flex; align-items:center; gap:12px; padding:7px 0; font-size:.92rem; color:var(--muted); opacity:.65;
  transition:color .3s ease, opacity .3s ease;}
.rp-step em {margin-left:auto; font-style:normal; font-size:.78rem; color:var(--muted); font-variant-numeric:tabular-nums;}
.rp-ic {width:20px; height:20px; border-radius:50%; border:2px solid var(--line); flex-shrink:0; position:relative;
  transition:background-color .3s ease, border-color .3s ease;}
.rp-step.active {color:var(--text); opacity:1;}
.rp-step.active .rp-ic {border-color:var(--line); border-top-color:var(--accent); animation:spin .8s linear infinite;}
.rp-step.active span::after {content:""; animation:dots 1.2s steps(1,end) infinite;}
.rp-step.done {color:var(--text); opacity:1;}
.rp-step.done .rp-ic {background:#10B981; border-color:#10B981; animation:pop .35s cubic-bezier(.2,.9,.3,1.4);}
.rp-step.done .rp-ic::after {content:""; position:absolute; left:5px; top:1px; width:5px; height:10px; border:solid #fff;
  border-width:0 2px 2px 0; transform:rotate(45deg);}

.kpi, [class*="st-key-card_"] {transition:background-color .35s ease, border-color .35s ease, color .35s ease, box-shadow .25s ease, transform .25s ease;}
.chip {transition:background-color .35s ease, color .35s ease, border-color .35s ease;}

@keyframes fadeUp {from {opacity:0; transform:translateY(10px);} to {opacity:1; transform:none;}}
@keyframes grow {from {width:0;}}
@keyframes ping {0% {transform:scale(1); opacity:.55;} 80%, 100% {transform:scale(2.6); opacity:0;}}
@keyframes ping2 {0% {transform:scale(.9); opacity:.5;} 100% {transform:scale(1.35); opacity:0;}}
@keyframes spin {to {transform:rotate(360deg);}}
@keyframes pop {0% {transform:scale(.6);} 60% {transform:scale(1.18);} 100% {transform:scale(1);}}
@keyframes shimmer {from {background-position:200% 0;} to {background-position:-200% 0;}}
@keyframes dots {0% {content:"";} 25% {content:".";} 50% {content:"..";} 75% {content:"...";}}
@media (max-width:640px) {.kpi .v {font-size:1.6rem;} .ttl {font-size:1.35rem;}}
@media (prefers-reduced-motion: reduce) {* {animation:none !important; transition:none !important;}}
"""

LOGO_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="38" viewBox="0 0 200 38">'
            '<rect x="0" y="3" width="32" height="32" rx="9" fill="#3B6CFF"/>'
            '<path d="M10 19l4.5 4.5L23 14" stroke="#fff" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
            '<text x="42" y="25" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="16" font-weight="600" fill="#FFFFFF">Agentic DataOps</text>'
            '</svg>')

ICONS = {
    "check": '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "db": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>',
}

THEME_PROBE = r"""<script>
(function () {
  function detect() {
    try {
      var d = window.parent.document, a = d.querySelector('.stApp') || d.body;
      var m = getComputedStyle(a).color.match(/[\d.]+/g);
      var lum = (0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2]) / 255;
      d.documentElement.setAttribute('data-dtheme', lum > 0.5 ? 'dark' : 'light');
    } catch (e) {}
  }
  detect();
  setInterval(detect, 300);
})();
</script>"""


def inject_css():
    light, dark = PALETTE["light"], PALETTE["dark"]

    def block(p):
        return "".join(f"--{k}:{v};" for k, v in p.items())

    css = (":root{" + block(light) + "}"
           + "@media (prefers-color-scheme: dark){:root:not([data-dtheme=\"light\"]){" + block(dark) + "}}"
           + ":root[data-dtheme=\"dark\"]{" + block(dark) + "}")
    font = "@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');"
    st.markdown("<style>" + font + css + STATIC_CSS + "</style>", unsafe_allow_html=True)
    with st.container(key="themeprobe"):
        components.html(THEME_PROBE, height=1)


def card(name):
    try:
        return st.container(key=f"card_{name}")
    except TypeError:
        return st.container(border=True)


def ctitle(text, sub=""):
    s = f'<div class="csub">{sub}</div>' if sub else ""
    st.markdown(f'<div class="ctitle">{text}</div>{s}', unsafe_allow_html=True)


class Loader:
    """Animated step-by-step progress card that updates in place."""

    def __init__(self, title, sub, labels):
        self.ph = st.empty()
        self.title, self.sub = title, sub
        self.steps = [{"label": l, "state": "pending", "dur": None} for l in labels]
        self.active = None
        self.t_step = None
        self._render()

    def _close_active(self, now):
        if self.active is not None:
            self.steps[self.active]["state"] = "done"
            self.steps[self.active]["dur"] = now - self.t_step

    def start(self, i):
        now = time.time()
        self._close_active(now)
        for j in range(i):
            if self.steps[j]["state"] == "pending":
                self.steps[j]["state"] = "done"
        self.steps[i]["state"] = "active"
        self.active, self.t_step = i, now
        self._render()

    def finish(self):
        self._close_active(time.time())
        for s in self.steps:
            if s["state"] != "done":
                s["state"] = "done"
        self.active = None
        self._render(complete=True)

    def clear(self):
        self.ph.empty()

    def _render(self, complete=False):
        n = len(self.steps)
        done = sum(1 for s in self.steps if s["state"] == "done")
        pct = 100 if complete else (done + (0.5 if self.active is not None else 0)) / n * 100
        rows = ""
        for s in self.steps:
            dur = f'<em>{s["dur"]:.1f} s</em>' if s["dur"] is not None else ""
            rows += (f'<div class="rp-step {s["state"]}"><i class="rp-ic"></i>'
                     f'<span>{html.escape(s["label"])}</span>{dur}</div>')
        body = (f'<div class="rp"><div class="rp-head"><div class="orb"></div><div>'
                f'<div class="ctitle">{html.escape(self.title)}</div><div class="csub" style="margin:0">{html.escape(self.sub)}</div>'
                f'</div></div><div class="rp-bar"><span style="--w:{pct:.0f}%"></span></div>{rows}</div>')
        self.ph.markdown(body, unsafe_allow_html=True)


def segmented(label, options, key):
    if hasattr(st, "segmented_control"):
        sel = st.segmented_control(label, options, default=options[0], key=key)
        if sel:
            st.session_state[key + "_last"] = sel
        return st.session_state.get(key + "_last", options[0])
    return st.radio(label, options, horizontal=True, key=key)


@st.cache_resource(show_spinner=False)
def load_agent():
    import agent
    return agent


@st.cache_resource(show_spinner=False)
def load_ge():
    import baseline_ge
    return baseline_ge


@st.cache_resource(show_spinner=False)
def _ready():
    return {"cost": False}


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
        return '<span class="chip ok"><span class="pulse"></span>All tables healthy</span>'
    return f'<span class="chip bad"><span class="pulse"></span>{len(issues)} issue(s) need attention</span>'


def header(title, sub=""):
    today = datetime.now().strftime("%d %b %Y")
    st.markdown(
        f'<div class="hdr"><div><div class="ttl">{title}</div><div class="sub">{sub}</div></div>'
        f'<div>{health_chip()}<span class="chip">{today}</span></div></div>', unsafe_allow_html=True)


def icon(name):
    return (f'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


def kpi(label, value, note, icon_name, chip=None, bar=None, target=None, warn=False):
    c = f'<span class="chip {chip[0]}">{chip[1]}</span>' if chip else ""
    b = ""
    if bar is not None:
        t = f'<i style="--t:{target}%"></i>' if target is not None else ""
        cls = "warnbar" if warn else ""
        b = f'<div class="bar"><span class="{cls}" style="--w:{bar:.0f}%"></span>{t}</div>'
    return (f'<div class="kpi"><div class="top"><div class="ico">{icon(icon_name)}</div><div class="l">{label}</div></div>'
            f'<div class="v">{value}</div><div class="n">{note} {c}</div>{b}</div>')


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
    header("Overview", "Pipeline health and benchmark summary")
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
            kpi("Verified resolved", f"{resolved:.0f}%", "Target above 85%", "check",
                ("ok", "Met") if resolved > 85 else ("warn", "Below target"), bar=resolved, target=85),
            kpi("False alarms", f"{false_alarm:.0f}%", "Target below 10%", "shield",
                ("ok", "Met") if false_alarm < 10 else ("warn", "Above target")),
            kpi("Time to fix", f"{secs:.1f} s", f"Alert-only: {HUMAN_MIN_ASSUMED} min assumed", "clock"),
            kpi("Exact data restore", f"{exact:.0f}%", f"Null spikes {null_exact:.0f}%", "db",
                ("warn", "Median fill") if null_exact < 100 else None, bar=exact, warn=True),
        ]
        st.markdown('<div class="kpis">' + "".join(cards) + "</div>", unsafe_allow_html=True)

    issues, _ = _health(st.session_state.get("db_version", 0))
    bad_tables = {i["table"] for i in issues}
    with card("tables"):
        ctitle("Pipeline tables", "Live row counts and health")
        try:
            counts = table_counts()
            chips = "".join(
                f'<span class="chip {"bad" if t in bad_tables else "ok"}">{t} · {n:,} rows</span>'
                for t, n in counts.items())
            st.markdown(chips, unsafe_allow_html=True)
        except Exception:
            st.caption("Could not read the database. Another script may be using it, or load_data.py has not been run.")

    left, right = st.columns([3, 2], gap="large")
    with left:
        with card("runs"):
            ctitle("Recent agent runs", "Runs started from the Live demo page")
            runs = read_runs()
            if runs.empty:
                st.caption("Nothing yet. Use the Live demo page and runs will appear here.")
            else:
                runs = runs.rename(columns={"time": "Time", "table": "Table", "failure": "Failure", "action": "Action",
                                            "result": "Result", "seconds": "Seconds", "cost_usd": "Cost ($)"})
                runs["Cost ($)"] = runs["Cost ($)"].map(lambda x: f"{x:.2f}")
                runs["Seconds"] = runs["Seconds"].map(lambda x: f"{x:.1f}")
                st.dataframe(runs, hide_index=True)
    with right:
        with card("compare"):
            ctitle("Agent vs Great Expectations", "From the randomized trial runs")
            if off is not None:
                hard = results("results_hard.csv")
                cmp_rows = [
                    ("Detection", f"{off['agent_detected'].mean() * 100:.0f}%", f"{off['ge_detected'].mean() * 100:.0f}%"),
                    ("False alarms", f"{(off['agent_fp'] > 0).mean() * 100:.0f}%", f"{(off['ge_fp'] > 0).mean() * 100:.0f}%"),
                    ("Auto-resolved", f"{off['resolved'].mean() * 100:.0f}%", "0%"),
                ]
                if hard is not None:
                    cmp_rows.append(("Hard cases (after fix)", f"{int(hard['policy_ok'].sum())}/{len(hard)}", "alerts only"))
                st.dataframe(pd.DataFrame(cmp_rows, columns=["", "Agent", "Great Expectations"]), hide_index=True)


def reset_pipeline():
    L = Loader("Resetting the pipeline", "Restoring every table from the source files",
               [f"Restoring {t}" for t in TABLES])
    try:
        for i, t in enumerate(TABLES):
            L.start(i)
            revert_table(t)
        L.finish()
        time.sleep(0.4)
    finally:
        L.clear()
    bump_version()


def run_demo(choice, gate_on):
    failure, table = FAILURES[choice]
    first = ("agent" not in sys.modules) or ("baseline_ge" not in sys.modules)
    labels = (["Loading the agent and models (first run only)"] if first else []) + [
        f"Injecting {choice.lower()} into {table}",
        "Running the Great Expectations baseline",
        "Detecting issues",
        "Retrieving fix patterns and diagnosing",
        "Checking the cost gate",
        "Applying the remediation",
        "Verifying the fix",
    ]
    off = 1 if first else 0
    L = Loader("Running the agent", f"{choice} on the {table} table", labels)
    try:
        if first:
            L.start(0)
        agent = load_agent()
        ge = load_ge()

        L.start(off + 0)
        revert_table(table)
        INJECTORS[failure]()

        L.start(off + 1)
        t0 = time.time()
        ge_types = sorted({f["type"] for f in ge.run_ge_checks()})
        ge_sec = time.time() - t0

        L.start(off + 2)
        t0 = time.time()
        final = {}
        for chunk in agent.app.stream({"issues": [], "records": [], "gate_enabled": gate_on}, stream_mode="updates"):
            for node, upd in chunk.items():
                if isinstance(upd, dict):
                    final.update(upd)
                if node in NODE_NEXT:
                    L.start(off + NODE_NEXT[node])
        sec = time.time() - t0
        L.finish()
        time.sleep(0.5)
    finally:
        L.clear()

    rec = next((r for r in final.get("records", []) if r["issue"]["type"] == failure), None)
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
    entry = {"time": datetime.now().strftime("%d %b %H:%M"), "table": table, "failure": choice,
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
        f'<span class="chip {cls}">{run["label"]}</span>'
        f'<span class="chip">Time {run["sec"]:.1f} s</span>'
        f'<span class="chip">Cost ${cost:.2f}</span>', unsafe_allow_html=True)

    left, right = st.columns(2, gap="large")
    with left:
        with card("trace"):
            ctitle("Agent trace", f"Table: {run['table']}")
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
                st.markdown('<div class="steps">' + "".join(step(i + 1, s) for i, s in enumerate(steps)) + "</div>",
                            unsafe_allow_html=True)
                if len(sentences) > 2:
                    with st.expander("Full diagnosis"):
                        st.write(full)
    with right:
        with card("ge"):
            ctitle("Great Expectations baseline", "Rule-based comparison")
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
    header("Live demo", "Inject a failure and watch the agent respond")
    with card("controls"):
        c1, c2 = st.columns([5, 2], gap="large")
        with c1:
            choice = segmented("Inject a failure", list(FAILURES), "fail_pick")
        with c2:
            gate_on = st.toggle(f"Cost gate (${DAILY_BUDGET:g}/day)", value=True)
        b1, b2, _ = st.columns([1.5, 1.4, 6], gap="small")
        run_clicked = b1.button("Inject and run agent", type="primary")
        reset_clicked = b2.button("Reset pipeline")

    if reset_clicked:
        reset_pipeline()
        st.session_state.pop("last_run", None)
        st.rerun()
    if run_clicked:
        st.session_state["last_run"] = run_demo(choice, gate_on)
        st.rerun()
    show_run(st.session_state.get("last_run"))


@st.cache_data(show_spinner=False)
def get_forecast():
    from forecast import forecast_next
    return forecast_next(7)


@st.cache_data(show_spinner=False)
def get_mape():
    from forecast import evaluate
    return evaluate()


def page_cost():
    header("Cost and FinOps", "Forecast spend and the cost gate")

    ready = _ready()
    if not ready["cost"]:
        L = Loader("Preparing the forecast", "Fitting the models on 120 days of simulated spend",
                   ["Loading the forecasting libraries", "Fitting XGBoost and Prophet",
                    "Backtesting the forecast accuracy"])
        try:
            L.start(0)
            import forecast  # noqa: F401
            L.start(1)
            get_forecast()
            L.start(2)
            get_mape()
            L.finish()
            time.sleep(0.5)
        finally:
            L.clear()
        ready["cost"] = True

    fc = get_forecast()
    C = estimate_cost("reingest_table", "orders")
    f = fc["forecast"].astype(float).tolist()
    days = [f"Day {i + 1}" for i in range(len(f))]

    with card("chart"):
        ctitle("Forecast spend and reingest decision",
               "Drag the slider: the budget line glides and each day's decision updates instantly")
        components.html(build_chart_html(f, days, C, float(DAILY_BUDGET), PALETTE), height=560)
        st.caption(f"The live demo uses a ${DAILY_BUDGET:g}/day budget (set in cost_model.py). "
                   "A deferred repair stays unresolved until there is budget headroom. "
                   "Spend history and costs are simulated.")

    left, right = st.columns(2, gap="large")
    with left:
        with card("mape"):
            ctitle("Forecast error (MAPE)", "Target below 12%")
            res = get_mape()
            st.dataframe(pd.DataFrame({"Model": [{"xgboost": "XGBoost"}.get(k, k.capitalize()) for k in res],
                                       "MAPE %": [round(v, 2) for v in res.values()]}), hide_index=True)
    with right:
        with card("costs"):
            ctitle("Action cost per run", "Actions under $1 skip the gate")
            rows = [("Rename column", "rename_column_back", "customers"),
                    ("Normalize categories", "normalize_categories", "products"),
                    ("Impute nulls", "impute_nulls", "payments"),
                    ("Cast type back", "cast_type_back", "order_items"),
                    ("Reingest table", "reingest_table", "orders")]
            data = [(n, f"${estimate_cost(a, t):.2f}", "Yes" if estimate_cost(a, t) >= GATE_MIN_COST else "No")
                    for n, a, t in rows]
            st.dataframe(pd.DataFrame(data, columns=["Action", "Est. cost", "Gated"]), hide_index=True)


def page_bench():
    header("Benchmarks", "Results from the randomized trial runs")
    off = results("results_gate_off.csv")
    on = results("results_gate_on.csv")
    if off is None:
        st.info("Run benchmark.py to create the results files.")
        return

    with card("perfail"):
        view = segmented("Cost gate", ["Off", "On"], "bench_view")
        df = on if (view == "On" and on is not None) else off
        ctitle("Per-failure results", f"{len(df)} randomized trials, cost gate {view.lower()}")
        g = df.groupby("failure")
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
        k = int(df["action_correct"].sum())
        lo, hi = wilson(k, len(df))
        st.caption(f"Overall action accuracy {k}/{len(df)}, 95% CI {lo:.1%} to {hi:.1%}. "
                   "Trials are randomized instances of a few scenario templates on one dataset.")

    left, right = st.columns(2, gap="large")
    with left:
        with card("time"):
            ctitle("Time to resolve", "Agent vs alert-only")
            ge_detect = off["ge_detect_sec"].mean()
            t_rows = [("Agent", f"{off['agent_mttr_sec'].mean():.1f} s", "Measured, all-in")]
            t_rows += [(f"Alert-only, {m} min response", f"{ge_detect + m * 60:.0f} s", "Assumed human response")
                       for m in (1, 5, 15)]
            st.dataframe(pd.DataFrame(t_rows, columns=["Setup", "Time", "Basis"]), hide_index=True)
    with right:
        with card("gate"):
            ctitle("Cost gate effect", "Gate off vs on")
            if on is not None:
                vd = on[on["failure"] == "VOLUME DROP"]
                deferred = int((vd["gate_decision"] == "DEFERRED").sum())
                wrong_on = int((on["action_correct"] == 0).sum())
                wrong_off = int((off["action_correct"] == 0).sum())
                deferred_all = int((on["gate_decision"] == "DEFERRED").sum())
                comp = pd.DataFrame({
                    "": ["Resolved", "Deferred by the gate", "Wrong action chosen",
                         "Remediation spend per trial", "Reingests deferred"],
                    "Gate off": [f"{off['resolved'].mean() * 100:.0f}%", "0%",
                                 f"{wrong_off / len(off) * 100:.0f}%", f"${off['cost_usd'].mean():.2f}", "0"],
                    "Gate on": [f"{on['resolved'].mean() * 100:.0f}%", f"{deferred_all / len(on) * 100:.0f}%",
                                f"{wrong_on / len(on) * 100:.0f}%", f"${on['cost_usd'].mean():.2f}",
                                f"{deferred} of {len(vd)}"],
                })
                st.dataframe(comp, hide_index=True)
                st.caption("The gate trades recovery for budget control. Spend is simulated.")
            else:
                st.caption("Run benchmark.py with the gate on to see this comparison.")

    after = results("results_hard.csv")
    before = results("results_hard_before_fix.csv")
    if after is not None:
        with card("hard"):
            ctitle("Hard cases", "Before and after the detector fix")
            a = after.groupby("case")["policy_ok"].mean() == 1.0
            out = pd.DataFrame({"Scenario": [s.capitalize() for s in a.index],
                                "After fix": ["Pass" if v else "Fail" for v in a.values]})
            if before is not None:
                b = before.groupby("case")["policy_ok"].mean() == 1.0
                out.insert(1, "Before fix", ["Pass" if b.get(s, False) else "Fail" for s in a.index])
            st.dataframe(out, hide_index=True)
            st.caption("The detector was improved after the before-fix run, so report both results.")


inject_css()
try:
    st.logo(LOGO_SVG, size="large")
except Exception:
    pass
st.sidebar.caption("Olist dataset, 5 tables")
nav = st.navigation([
    st.Page(page_overview, title="Overview", icon=":material/dashboard:", default=True),
    st.Page(page_live, title="Live demo", icon=":material/play_circle:"),
    st.Page(page_cost, title="Cost and FinOps", icon=":material/payments:"),
    st.Page(page_bench, title="Benchmarks", icon=":material/bar_chart:"),
])
nav.run()