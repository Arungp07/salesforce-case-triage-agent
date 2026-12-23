"""RAG search over the knowledge base, using a vector database (Chroma).

How it works:
  1. Each article is turned into an embedding: a list of numbers that captures its meaning.
  2. Chroma stores the embeddings.
  3. A search question is embedded the same way; Chroma returns the closest articles.
So "I got a new phone and can't sign in" can find the multi-factor article even though
they share almost no words (the old keyword search could not).

Chroma's default embedding model runs on your computer (no extra account or API key).
The first run downloads it once.
"""
import json
import pathlib

import chromadb

KB_PATH = pathlib.Path(__file__).parent / "data" / "knowledge_base.json"
DB_PATH = pathlib.Path(__file__).parent / ".chroma"
MIN_SCORE = 0.25  # ignore weaker matches; tune this with retrieval_evals.py

_collection = None


def load_articles() -> list:
    return json.loads(KB_PATH.read_text(encoding="utf-8"))


def build_index(client=None, embedding_function=None):
    """Create (or refresh) the vector index from data/knowledge_base.json."""
    global _collection
    client = client or chromadb.PersistentClient(path=str(DB_PATH))
    options = {"metadata": {"hnsw:space": "cosine"}}  # score = cosine similarity
    if embedding_function is not None:
        options["embedding_function"] = embedding_function
    collection = client.get_or_create_collection("knowledge_base", **options)

    articles = load_articles()
    ids = [a["id"] for a in articles]
    # One article = one chunk. Longer documents would be split into chunks first.
    collection.upsert(
        ids=ids,
        documents=[f"{a['title']}. {a['body']}" for a in articles],
        metadatas=[{"title": a["title"], "body": a["body"]} for a in articles],
    )
    stale = set(collection.get()["ids"]) - set(ids)  # articles removed from the file
    if stale:
        collection.delete(ids=list(stale))
    _collection = collection
    return collection


def search(query: str, k: int = 3, min_score: float = MIN_SCORE) -> list:
    """Return up to k articles, best first, each with a similarity score (1.0 = identical)."""
    collection = _collection or build_index()
    result = collection.query(query_texts=[query], n_results=k)
    hits = []
    for art_id, meta, dist in zip(result["ids"][0], result["metadatas"][0], result["distances"][0]):
        score = round(1 - dist, 3)
        if score >= min_score:
            hits.append({"id": art_id, "title": meta["title"], "body": meta["body"], "score": score})
    return hits


def search_knowledge(query: str) -> list:
    """The tool the agent calls (same name and input as the keyword version)."""
    return search(query)
