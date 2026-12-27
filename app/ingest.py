"""Document ingestion: normalize -> chunk (with overlap) -> embed -> store."""
from .config import settings
from .store import Chunk, new_id


def chunk_text(text: str, size: int | None = None, overlap: int | None = None) -> list[str]:
    size = size or settings.chunk_size
    overlap = overlap or settings.chunk_overlap
    text = " ".join(text.split())
    if len(text) <= size:
        return [text] if text else []
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        # Prefer breaking on a sentence/space boundary near the end.
        if end < len(text):
            cut = max(text.rfind(". ", start, end), text.rfind(" ", start, end))
            if cut > start + size // 2:
                end = cut + 1
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [c for c in chunks if c]

async def ingest_document(store, embedder, title: str, text: str,
                          workspace_id: str = "demo") -> dict:
    pieces = chunk_text(text)
    # Title-weighted embedding: titles carry strong topical signal.
    vectors = await embedder.embed([f"{title}. {title}. {piece}" for piece in pieces])
    doc_id = new_id()
    chunks = [Chunk(id=new_id(), doc_id=doc_id, title=title, text=p,
                    workspace_id=workspace_id, embedding=v)
              for p, v in zip(pieces, vectors, strict=True)]
    await store.add(chunks)
    return {"doc_id": doc_id, "title": title, "chunks": len(chunks),
            "workspace_id": workspace_id}
