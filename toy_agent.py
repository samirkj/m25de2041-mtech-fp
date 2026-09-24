import os
from typing import TypedDict
from dotenv import load_dotenv
from langgraph.graph import StateGraph, END
from langchain_groq import ChatGroq
import chromadb
from sentence_transformers import SentenceTransformer

load_dotenv()

# --- Set up ChromaDB with a few seeded historical fix patterns ---
chroma_client = chromadb.PersistentClient(path="./chroma_db")
collection = chroma_client.get_or_create_collection(name="fix_patterns")
embedder = SentenceTransformer("all-MiniLM-L6-v2")

seed_patterns = [
    {"id": "fix1", "text": "Schema drift: column renamed upstream (e.g. customer_id -> cust_id). Fix: detect rename via fuzzy column match, apply column remap in ETL config, re-run pipeline."},
    {"id": "fix2", "text": "Null spike: a column suddenly has over 20% null values due to an upstream source outage. Fix: flag affected rows, apply last-known-good imputation or hold the batch until source recovers."},
    {"id": "fix3", "text": "Type mismatch: a numeric column starts arriving as string (e.g. '1200' instead of 1200) after a source format change. Fix: add explicit type coercion step, alert if coercion fails for over 5% of rows."},
    {"id": "fix4", "text": "Volume drop: daily row count drops more than 50% below the 7-day rolling average, indicating a broken upstream extract. Fix: pause downstream consumers, alert, and re-trigger extract once source confirms fix."},
]

if collection.count() == 0:
    embeddings = embedder.encode([p["text"] for p in seed_patterns]).tolist()
    collection.add(
        ids=[p["id"] for p in seed_patterns],
        documents=[p["text"] for p in seed_patterns],
        embeddings=embeddings,
    )
    print(f"Seeded {len(seed_patterns)} fix patterns into ChromaDB.")
else:
    print(f"ChromaDB already has {collection.count()} fix patterns, skipping seed.")


# --- LangGraph state ---
class AgentState(TypedDict):
    failure_description: str
    retrieved_context: str
    diagnosis: str


# --- Nodes ---
def retrieve_context(state: AgentState) -> AgentState:
    query_embedding = embedder.encode([state["failure_description"]]).tolist()
    results = collection.query(query_embeddings=query_embedding, n_results=2)
    docs = results["documents"][0] if results["documents"] else []
    state["retrieved_context"] = "\n---\n".join(docs)
    return state


llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0)


def diagnose(state: AgentState) -> AgentState:
    prompt = f"""You are a data pipeline diagnosis agent.

A failure was detected:
{state['failure_description']}

Here are similar historical fix patterns retrieved from a knowledge base:
{state['retrieved_context']}

Based on these, diagnose the likely root cause and propose a specific remediation. Be concise (3-4 sentences)."""
    response = llm.invoke(prompt)
    state["diagnosis"] = response.content
    return state


def respond(state: AgentState) -> AgentState:
    print("\n=== DIAGNOSIS ===")
    print(state["diagnosis"])
    return state


# --- Build the graph ---
graph = StateGraph(AgentState)
graph.add_node("retrieve_context", retrieve_context)
graph.add_node("diagnose", diagnose)
graph.add_node("respond", respond)

graph.set_entry_point("retrieve_context")
graph.add_edge("retrieve_context", "diagnose")
graph.add_edge("diagnose", "respond")
graph.add_edge("respond", END)

app = graph.compile()


# --- Run it ---
if __name__ == "__main__":
    app.invoke({
        "failure_description": "schema drift detected: customer_id column renamed to cust_id in orders_table",
        "retrieved_context": "",
        "diagnosis": "",
    })