import chromadb
from sentence_transformers import SentenceTransformer

_client = chromadb.PersistentClient(path="./chroma_db")
_collection = _client.get_or_create_collection(name="fix_patterns")
_embedder = SentenceTransformer("all-MiniLM-L6-v2")

SEED_PATTERNS = [
    {"id": "fix1", "text": "Schema drift: column renamed upstream (e.g. customer_id -> cust_id). Fix: detect rename via fuzzy column match, apply column remap in ETL config, re-run pipeline."},
    {"id": "fix2", "text": "Null spike: a column suddenly has over 20% null values due to an upstream source outage. Fix: flag affected rows, apply last-known-good imputation or hold the batch until source recovers."},
    {"id": "fix3", "text": "Type mismatch: a numeric column starts arriving as string (e.g. '1200' instead of 1200) after a source format change. Fix: add explicit type coercion step, alert if coercion fails for over 5% of rows."},
    {"id": "fix4", "text": "Volume drop: daily row count drops more than 50% below the 7-day rolling average, indicating a broken upstream extract. Fix: pause downstream consumers, alert, and re-trigger extract once source confirms fix."},
    {"id": "fix5", "text": "Categorical inconsistency: a category column shows many more distinct values than expected due to inconsistent casing or formatting (e.g. 'electronics' vs 'ELECTRONICS'). Fix: normalize casing/formatting via a standardization step, maintain a canonical category mapping."},
]

def seed_if_needed():
    if _collection.count() == 0:
        embeddings = _embedder.encode([p["text"] for p in SEED_PATTERNS]).tolist()
        _collection.add(
            ids=[p["id"] for p in SEED_PATTERNS],
            documents=[p["text"] for p in SEED_PATTERNS],
            embeddings=embeddings,
        )
        print(f"Seeded {len(SEED_PATTERNS)} fix patterns into ChromaDB.")

def retrieve_context(query, n_results=2):
    query_embedding = _embedder.encode([query]).tolist()
    results = _collection.query(query_embeddings=query_embedding, n_results=n_results)
    docs = results["documents"][0] if results["documents"] else []
    return "\n---\n".join(docs)