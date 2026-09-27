from typing import TypedDict, List
from dotenv import load_dotenv
from langgraph.graph import StateGraph, END
from langchain_groq import ChatGroq

from detectors import run_health_checks
from rag_store import seed_if_needed, retrieve_context

load_dotenv()
seed_if_needed()

llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0)

class AgentState(TypedDict):
    issues: List[str]
    diagnoses: List[str]

def detect(state: AgentState) -> AgentState:
    issues = run_health_checks()
    state["issues"] = issues
    print(f"Detected {len(issues)} issue(s).")
    return state

def diagnose_all(state: AgentState) -> AgentState:
    diagnoses = []
    for issue in state["issues"]:
        context = retrieve_context(issue)
        prompt = f"""You are a data pipeline diagnosis agent.

A failure was detected:
{issue}

Similar historical fix patterns retrieved from a knowledge base:
{context}

Diagnose the likely root cause and propose a specific remediation. Be concise (3-4 sentences)."""
        response = llm.invoke(prompt)
        diagnoses.append(response.content)
    state["diagnoses"] = diagnoses
    return state

def report(state: AgentState) -> AgentState:
    if not state["issues"]:
        print("Pipeline healthy - no action needed.")
        return state
    for issue, diagnosis in zip(state["issues"], state["diagnoses"]):
        print(f"\n--- ISSUE ---\n{issue}")
        print(f"--- DIAGNOSIS ---\n{diagnosis}")
    return state

def route_after_detect(state: AgentState):
    return "diagnose_all" if state["issues"] else "report"

graph = StateGraph(AgentState)
graph.add_node("detect", detect)
graph.add_node("diagnose_all", diagnose_all)
graph.add_node("report", report)
graph.set_entry_point("detect")
graph.add_conditional_edges("detect", route_after_detect, {"diagnose_all": "diagnose_all", "report": "report"})
graph.add_edge("diagnose_all", "report")
graph.add_edge("report", END)

app = graph.compile()

if __name__ == "__main__":
    app.invoke({"issues": [], "diagnoses": []})