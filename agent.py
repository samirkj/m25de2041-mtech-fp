import re
from functools import lru_cache
from typing import TypedDict, List
from dotenv import load_dotenv
from langgraph.graph import StateGraph, END
from langchain_groq import ChatGroq

from detectors import run_health_checks
from rag_store import seed_if_needed, retrieve_context
from remediation import ACTIONS, execute_action
from cost_model import estimate_cost, DAILY_BUDGET, GATE_MIN_COST

load_dotenv()
seed_if_needed()
llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0)

MENU = "\n".join(f"- {name}: {a['desc']}" for name, a in ACTIONS.items())

class AgentState(TypedDict, total=False):
    issues: List[dict]
    records: List[dict]
    forecast_spend: float   # forecasted spend for today; if absent, the forecaster is called
    gate_enabled: bool      # set False to disable the cost gate (used for ablations)

@lru_cache(maxsize=1)
def todays_forecast():
    from forecast import forecast_next
    return float(forecast_next(1)["forecast"].iloc[0])

def detect(state: AgentState) -> AgentState:
    state["issues"] = run_health_checks()
    print(f"Detected {len(state['issues'])} issue(s).")
    return state

def plan(state: AgentState) -> AgentState:
    records = []
    for issue in state["issues"]:
        context = retrieve_context(issue["message"])
        prompt = f"""You are a data pipeline remediation agent.

Detected failure:
{issue['message']}

Similar historical fix patterns:
{context}

Available actions:
{MENU}

First, in 2-3 sentences, diagnose the root cause. Then on the final line write exactly:
ACTION: <one action name from the list>"""
        text = llm.invoke(prompt).content
        found = [m.lower() for m in re.findall(r"ACTION\W+([A-Za-z_]+)", text, re.IGNORECASE)]
        valid = [m for m in found if m in ACTIONS]
        action = valid[-1] if valid else "escalate_to_human"
        records.append({"issue": issue, "diagnosis": text, "action": action})
    state["records"] = records
    return state

def cost_gate(state: AgentState) -> AgentState:
    gate_on = state.get("gate_enabled", True)
    forecast = state.get("forecast_spend")
    spent = 0.0
    for r in state["records"]:
        est = estimate_cost(r["action"], r["issue"]["table"])
        r["est_cost"] = est
        r["gate"] = "APPROVED"
        if gate_on and est >= GATE_MIN_COST:
            if forecast is None:
                forecast = todays_forecast()
            r["forecast_spend"] = round(forecast, 2)
            if forecast + spent + est > DAILY_BUDGET:
                r["gate"] = "DEFERRED"
        if r["gate"] == "APPROVED":
            spent += est
    return state

def remediate(state: AgentState) -> AgentState:
    for r in state["records"]:
        if r["gate"] == "DEFERRED":
            r["status"] = "DEFERRED"
            r["detail"] = "Held by cost gate; retry when forecasted spend leaves headroom"
        else:
            r["status"], r["detail"] = execute_action(r["action"], r["issue"])
    return state

def verify(state: AgentState) -> AgentState:
    remaining = {(i["type"], i["table"]) for i in run_health_checks()}
    for r in state["records"]:
        r["resolved"] = (r["issue"]["type"], r["issue"]["table"]) not in remaining
    return state

def report(state: AgentState) -> AgentState:
    if not state["issues"]:
        print("Pipeline healthy - no action needed.")
        return state
    for r in state["records"]:
        print(f"\n--- ISSUE ---\n{r['issue']['message']}")
        print(f"--- ACTION CHOSEN --- {r['action']}  (est. cost ${r['est_cost']:.2f}, gate: {r['gate']})")
        print(f"--- RESULT --- {r['status']}: {r['detail']}")
        print(f"--- VERIFIED RESOLVED --- {r['resolved']}")
    return state

graph = StateGraph(AgentState)
graph.add_node("detect", detect)
graph.add_node("plan", plan)
graph.add_node("cost_gate", cost_gate)
graph.add_node("remediate", remediate)
graph.add_node("verify", verify)
graph.add_node("report", report)
graph.set_entry_point("detect")
graph.add_conditional_edges("detect", lambda s: "plan" if s["issues"] else "report",
                            {"plan": "plan", "report": "report"})
graph.add_edge("plan", "cost_gate")
graph.add_edge("cost_gate", "remediate")
graph.add_edge("remediate", "verify")
graph.add_edge("verify", "report")
graph.add_edge("report", END)
app = graph.compile()

if __name__ == "__main__":
    app.invoke({"issues": [], "records": []})