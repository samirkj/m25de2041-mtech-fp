import chromadb
from sentence_transformers import SentenceTransformer
from fix_patterns import PATTERNS

_client = chromadb.PersistentClient(path="./chroma_db")
_collection = _client.get_or_create_collection(name="fix_patterns")
_embedder = SentenceTransformer("all-MiniLM-L6-v2")

def seed_if_needed():
    """Upserts all patterns, so edits to fix_patterns.py take effect on the next run."""
    embeddings = _embedder.encode([p["text"] for p in PATTERNS]).tolist()
    _collection.upsert(
        ids=[p["id"] for p in PATTERNS],
        documents=[p["text"] for p in PATTERNS],
        embeddings=embeddings,
    )
    print(f"Knowledge base ready: {_collection.count()} fix patterns.")

def retrieve_context(query, n_results=3):
    query_embedding = _embedder.encode([query]).tolist()
    results = _collection.query(query_embeddings=query_embedding, n_results=n_results)
    docs = results["documents"][0] if results["documents"] else []
    return "\n---\n".join(docs)