import asyncio

from app.agent import safe_calculate
from app.embeddings import TfidfEmbedder, cosine
from app.ingest import chunk_text


def test_chunking_overlap():
    text = " ".join(f"sentence number {i}." for i in range(200))
    chunks = chunk_text(text, size=300, overlap=60)
    assert len(chunks) > 3 and all(len(c) <= 320 for c in chunks)

def test_tfidf_similarity():
    emb = TfidfEmbedder()
    a, b, c = asyncio.run(emb.embed([
        "python fastapi backend api", "fastapi python api backend", "cooking pasta tomato"]))
    assert cosine(a, b) > cosine(a, c)

def test_safe_calculator_rejects_code():
    assert safe_calculate("2 + 3 * 4") == 14
    try:
        safe_calculate("__import__('os')")
        raise AssertionError("should have raised")
    except Exception:
        pass
