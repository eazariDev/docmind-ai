import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

client = TestClient(app)
AUTH = {"X-API-Key": settings.demo_api_key}

DOC = ("FastAPI is a modern Python web framework for building APIs. "
       "It uses type hints and Pydantic for validation. "
       "Retrieval augmented generation combines search with language models "
       "so answers can cite source documents.")


@pytest.fixture(scope="module", autouse=True)
def ingest():
    r = client.post("/documents", json={"title": "FastAPI & RAG notes", "text": DOC},
                    headers=AUTH)
    assert r.status_code == 201
    assert r.json()["chunks"] >= 1


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.json()["product"] == "DocMind AI"


def test_metrics():
    r = client.get("/metrics")
    assert r.status_code == 200 and r.json()["documents_ingested"] >= 1


def test_chat_returns_citations():
    r = client.post("/chat", headers=AUTH,
                    json={"question": "What does retrieval augmented generation combine?"})
    assert r.status_code == 200
    body = r.json()
    assert body["citations"], body
    assert body["citations"][0]["title"] == "FastAPI & RAG notes"
    assert any(t["tool"] == "search_docs" for t in body["tool_calls"])
    assert body["conversation_id"] and body["message_id"]


def test_agent_calculator_tool():
    r = client.post("/chat", headers=AUTH, json={"question": "What is 12 * (3 + 4)?"})
    assert r.status_code == 200
    assert "= 84" in r.json()["answer"]


def test_search_endpoint():
    r = client.get("/search", params={"q": "Pydantic validation"}, headers=AUTH)
    assert r.status_code == 200 and r.json()["results"]


def test_streaming_sse():
    with client.stream("POST", "/chat/stream", headers=AUTH,
                       json={"question": "What is FastAPI?"}) as r:
        text = "".join(r.iter_text())
    assert "event: token" in text and "event: done" in text
    assert "event: conversation" in text


def test_validation_error():
    assert client.post("/documents", headers=AUTH,
                       json={"title": "", "text": ""}).status_code == 422


def test_ui_pages_served_without_cdn():
    for path, marker in [("/", "DocMind"), ("/admin", "Admin dashboard"),
                         ("/widget", "DocMind Assistant")]:
        r = client.get(path)
        assert r.status_code == 200 and marker in r.text
        assert "https://cdn" not in r.text and "unpkg" not in r.text
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/widget.js").status_code == 200
