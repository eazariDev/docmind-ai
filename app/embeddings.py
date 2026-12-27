"""Embeddings abstraction.

Default: local TF-IDF hashing embedder — zero cost, no API key, deterministic,
so the whole service (and its tests/demo) runs offline.
Optional: OpenAI-compatible /embeddings endpoint when RAG_OPENAI_API_KEY is set.
"""
import hashlib
import math
import re
from collections import Counter

import httpx

from .config import settings

DIM = 1024  # larger space = fewer hash collisions, better demo retrieval
_TOKEN = re.compile(r"[a-z0-9]+")

def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())

class TfidfEmbedder:
    """Hashed TF embedding with sublinear TF; cosine similarity does the rest."""
    dim = DIM
    async def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * DIM
            for tok, count in Counter(tokenize(text)).items():
                idx = int(hashlib.md5(tok.encode()).hexdigest(), 16) % DIM
                vec[idx] += 1.0 + math.log(count)
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out

class OpenAIEmbedder:
    dim = 1536
    async def embed(self, texts: list[str]) -> list[list[float]]:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                f"{settings.openai_base_url}/embeddings",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={"model": settings.embedding_model, "input": texts},
            )
            r.raise_for_status()
            return [d["embedding"] for d in r.json()["data"]]

def get_embedder():
    return OpenAIEmbedder() if settings.openai_api_key else TfidfEmbedder()

def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b, strict=True))  # vectors are L2-normalized / assumed so
