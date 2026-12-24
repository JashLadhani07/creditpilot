"""Public knowledge only. Never add user data here."""
import os, re
from knowledge import DOCS

def _keyword(q):
    words = set(re.findall(r"\w{4,}", q.lower()))
    return sorted(range(len(DOCS)), key=lambda i: -len(words & set(re.findall(r"\w{4,}", DOCS[i][0].lower()))))[:2]

def search(q):
    method, error = "vector", None
    try:
        import chromadb
        c = chromadb.PersistentClient(os.getenv("CHROMA_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "chroma"))).get_or_create_collection("knowledge")
        c.upsert(ids=[str(i) for i in range(len(DOCS))], documents=[d[0] for d in DOCS])
        hits = [int(i) for i in c.query(query_texts=[q], n_results=2)["ids"][0]]
    except Exception as e:
        hits, method, error = _keyword(q), "keyword", f"{type(e).__name__}: {e}"[:200]
    return {"method": method, "error": error, "results": [dict(zip(["text", "source", "date"], DOCS[i])) for i in hits]}
