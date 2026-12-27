"""Vector store interface (workspace-scoped).

InMemoryStore ships by default. PgVectorStore documents the production
swap-in (same interface) for Postgres + pgvector — see docker-compose.yml.
Every chunk belongs to a workspace; search/list/delete are always scoped to
one workspace so tenants can never see each other's documents.
"""
import time
import uuid
from dataclasses import dataclass, field
from typing import Protocol

from .embeddings import cosine


@dataclass
class Chunk:
    id: str
    doc_id: str
    title: str
    text: str
    workspace_id: str = "demo"
    embedding: list[float] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)


@dataclass
class SearchHit:
    chunk: Chunk
    score: float


class VectorStore(Protocol):
    async def add(self, chunks: list[Chunk]) -> None: ...
    async def search(self, query_vec: list[float], top_k: int,
                     workspace_id: str) -> list[SearchHit]: ...
    async def list_documents(self, workspace_id: str) -> list[dict]: ...
    async def delete_document(self, workspace_id: str, doc_id: str) -> bool: ...
    async def stats(self, workspace_id: str | None = None) -> dict: ...


class InMemoryStore:
    def __init__(self) -> None:
        self._chunks: list[Chunk] = []

    async def add(self, chunks: list[Chunk]) -> None:
        self._chunks.extend(chunks)

    async def search(self, query_vec: list[float], top_k: int = 4,
                     workspace_id: str = "demo") -> list[SearchHit]:
        scored = [SearchHit(c, cosine(query_vec, c.embedding))
                  for c in self._chunks if c.workspace_id == workspace_id]
        scored.sort(key=lambda h: h.score, reverse=True)
        return [h for h in scored[:top_k] if h.score > 0]

    async def list_documents(self, workspace_id: str) -> list[dict]:
        docs: dict[str, dict] = {}
        for c in self._chunks:
            if c.workspace_id != workspace_id:
                continue
            doc = docs.setdefault(c.doc_id, {
                "doc_id": c.doc_id, "title": c.title, "chunks": 0,
                "characters": 0, "created_at": c.created_at,
                "preview": c.text[:200]})
            doc["chunks"] += 1
            doc["characters"] += len(c.text)
            doc["created_at"] = min(doc["created_at"], c.created_at)
        return sorted(docs.values(), key=lambda d: d["created_at"], reverse=True)

    async def delete_document(self, workspace_id: str, doc_id: str) -> bool:
        before = len(self._chunks)
        self._chunks = [c for c in self._chunks
                        if not (c.workspace_id == workspace_id and c.doc_id == doc_id)]
        return len(self._chunks) < before

    async def stats(self, workspace_id: str | None = None) -> dict:
        chunks = [c for c in self._chunks
                  if workspace_id is None or c.workspace_id == workspace_id]
        return {"backend": "in-memory", "chunks": len(chunks),
                "documents": len({c.doc_id for c in chunks})}


class PgVectorStore:
    """Production implementation sketch (requires asyncpg + pgvector).

    CREATE EXTENSION IF NOT EXISTS vector;
    CREATE TABLE chunks (id uuid PRIMARY KEY, workspace_id uuid NOT NULL,
                         doc_id uuid, title text, text text,
                         embedding vector(1536), created_at timestamptz);
    CREATE INDEX ON chunks USING hnsw (embedding vector_cosine_ops);
    CREATE INDEX ON chunks (workspace_id, doc_id);
    -- search: SELECT ..., 1 - (embedding <=> $1) AS score FROM chunks
    --         WHERE workspace_id = $2 ORDER BY embedding <=> $1 LIMIT $3;
    """

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    async def add(self, chunks: list[Chunk]) -> None:
        raise NotImplementedError("Wire asyncpg pool here; interface matches InMemoryStore")

    async def search(self, query_vec: list[float], top_k: int = 4,
                     workspace_id: str = "demo") -> list[SearchHit]:
        raise NotImplementedError

    async def list_documents(self, workspace_id: str) -> list[dict]:
        raise NotImplementedError

    async def delete_document(self, workspace_id: str, doc_id: str) -> bool:
        raise NotImplementedError

    async def stats(self, workspace_id: str | None = None) -> dict:
        return {"backend": "pgvector"}


def new_id() -> str:
    return uuid.uuid4().hex
