"""Optional local-only semantic retrieval with a deterministic lexical fallback."""
from __future__ import annotations

import math
import os
import urllib.request
import json
from urllib.parse import urlparse


class LocalOllamaEmbeddings:
    def __init__(self, base_url: str, model: str, timeout: float = 4.0):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def embed(self, texts: list[str]) -> list[list[float]]:
        payload = json.dumps({"model": self.model, "input": texts}).encode("utf-8")
        request = urllib.request.Request(self.base_url + "/api/embed", data=payload,
                                         headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        vectors = data.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ValueError("Local embedding service returned an invalid response")
        if any(not isinstance(v, list) or not v for v in vectors):
            raise ValueError("Local embedding service returned an empty vector")
        return vectors


class SemanticRetriever:
    def __init__(self, store, embedder=None):
        self.store = store
        self.embedder = embedder

    def search(self, query: str, limit: int = 8) -> dict:
        if self.embedder is None:
            return {"method": "lexical_fallback", "items": self.store.retrieve(query, limit)}
        records = self.store.all_items(200)
        if not records:
            return {"method": "local_embeddings", "items": []}
        try:
            vectors = self.embedder.embed([query] + [row["category"] + ". " + row["content"] for row in records])
            q = vectors[0]
            ranked = []
            for row, vector in zip(records, vectors[1:]):
                if len(q) != len(vector):
                    raise ValueError("Embedding vector dimensions do not match")
                dot = sum(a * b for a, b in zip(q, vector))
                norm = math.sqrt(sum(a*a for a in q) * sum(b*b for b in vector))
                score = dot / norm if norm else 0.0
                if score > 0:
                    ranked.append({**row, "score": round(score, 6)})
            ranked.sort(key=lambda row: (-row["score"], row["id"]))
            return {"method": "local_embeddings", "items": ranked[:limit]}
        except Exception as exc:
            return {"method": "lexical_fallback", "reason": type(exc).__name__, "items": self.store.retrieve(query, limit)}


def configured_retriever(store):
    base_url = os.getenv("OLLAMA_BASE_URL", "").strip()
    model = os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text").strip()
    if not base_url:
        return SemanticRetriever(store)
    parsed = urlparse(base_url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "host.docker.internal"}:
        raise ValueError("OLLAMA_BASE_URL must point to a local Ollama service over HTTP")
    return SemanticRetriever(store, LocalOllamaEmbeddings(base_url, model))
