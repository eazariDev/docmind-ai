"""Platform tests: auth, tenancy isolation, analytics, history, feedback,
audit log, document management and per-key rate limiting."""
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.platform import PLANS

client = TestClient(app)
DEMO = {"X-API-Key": settings.demo_api_key}


def _make_workspace(name="Tenant Co", plan="starter"):
    r = client.post("/api/v1/workspaces", headers=DEMO,
                    json={"name": name, "plan": plan})
    assert r.status_code == 201, r.text
    body = r.json()
    return body["workspace"], {"X-API-Key": body["api_key"]}


def test_auth_required_and_invalid_key_rejected():
    assert client.post("/api/v1/chat", json={"question": "hi"}).status_code == 401
    assert client.get("/api/v1/documents").status_code == 401
    bad = client.get("/api/v1/documents", headers={"X-API-Key": "dm_live_nope"})
    assert bad.status_code == 401
    ok = client.get("/api/v1/workspace", headers=DEMO)
    assert ok.status_code == 200 and ok.json()["id"] == "demo"
    bearer = client.get("/api/v1/workspace",
                        headers={"Authorization": f"Bearer {settings.demo_api_key}"})
    assert bearer.status_code == 200


def test_scope_enforcement():
    _, admin = _make_workspace("Scope Co")
    r = client.post("/api/v1/api-keys", headers=admin,
                    json={"name": "widget", "scopes": ["chat"]})
    assert r.status_code == 201
    chat_only = {"X-API-Key": r.json()["api_key"]}
    assert client.post("/api/v1/chat", headers=chat_only,
                       json={"question": "hello"}).status_code == 200
    # chat-only key cannot read documents or analytics, nor ingest
    assert client.get("/api/v1/documents", headers=chat_only).status_code == 403
    assert client.get("/api/v1/analytics", headers=chat_only).status_code == 403
    assert client.post("/api/v1/documents", headers=chat_only,
                       json={"title": "x", "text": "y"}).status_code == 403


def test_tenancy_isolation_documents_search_chat():
    ws_a, key_a = _make_workspace("Alpha Insurance")
    ws_b, key_b = _make_workspace("Beta Travel")
    secret = "Alpha secret policy: claims are settled within nine days."
    r = client.post("/api/v1/documents", headers=key_a,
                    json={"title": "Alpha claims", "text": secret})
    assert r.status_code == 201 and r.json()["workspace_id"] == ws_a["id"]

    # Tenant B sees none of A's documents, search hits or chat citations.
    assert client.get("/api/v1/documents", headers=key_b).json()["count"] == 0
    hits_b = client.get("/api/v1/search", headers=key_b,
                        params={"q": "claims settled nine days"}).json()["results"]
    assert all("Alpha" not in h["title"] for h in hits_b)
    chat_b = client.post("/api/v1/chat", headers=key_b,
                         json={"question": "How fast are claims settled?"}).json()
    assert all(c["title"] != "Alpha claims" for c in chat_b["citations"])
    assert "nine days" not in chat_b["answer"]

    # Tenant A does find its own document.
    hits_a = client.get("/api/v1/search", headers=key_a,
                        params={"q": "claims settled"}).json()["results"]
    assert hits_a and hits_a[0]["title"] == "Alpha claims"
    # Cross-tenant conversation access is a 404, not a leak.
    conv_a = client.post("/api/v1/chat", headers=key_a,
                         json={"question": "claims?"}).json()["conversation_id"]
    assert client.get(f"/api/v1/conversations/{conv_a}",
                      headers=key_b).status_code == 404


def test_conversation_history_and_feedback():
    _, key = _make_workspace("History Co")
    client.post("/api/v1/documents", headers=key, json={
        "title": "Opening hours",
        "text": "Our support desk is open Monday to Friday, 9 to 17."})
    first = client.post("/api/v1/chat", headers=key,
                        json={"question": "When is support open?"}).json()
    conv_id, msg_id = first["conversation_id"], first["message_id"]
    second = client.post("/api/v1/chat", headers=key, json={
        "question": "And on weekends?", "conversation_id": conv_id}).json()
    assert second["conversation_id"] == conv_id

    history = client.get(f"/api/v1/conversations/{conv_id}", headers=key).json()
    roles = [m["role"] for m in history["messages"]]
    assert roles == ["user", "assistant", "user", "assistant"]

    fb = client.post(f"/api/v1/messages/{msg_id}/feedback", headers=key,
                     json={"rating": "up"})
    assert fb.status_code == 200 and fb.json()["feedback"] == "up"
    assert client.post(f"/api/v1/messages/{msg_id}/feedback", headers=key,
                       json={"rating": "meh"}).status_code == 422


def test_analytics_and_audit_log():
    _, key = _make_workspace("Metrics Co")
    client.post("/api/v1/documents", headers=key, json={
        "title": "Warranty", "text": "Every product includes a two year warranty."})
    chat = client.post("/api/v1/chat", headers=key,
                       json={"question": "How long is the warranty?"}).json()
    client.post(f"/api/v1/messages/{chat['message_id']}/feedback", headers=key,
                json={"rating": "up"})

    an = client.get("/api/v1/analytics", headers=key).json()
    assert an["totals"]["chats"] >= 1
    assert an["totals"]["documents"] == 1 and an["totals"]["chunks"] >= 1
    assert an["quality"]["feedback_up"] == 1
    assert an["quality"]["satisfaction_rate"] == 1.0
    assert an["latency_ms"]["samples"] >= 1 and an["latency_ms"]["avg"] is not None
    assert len(an["daily_chats_7d"]) == 7
    assert an["daily_chats_7d"][-1]["chats"] >= 1
    assert an["top_questions"][0]["question"] == "How long is the warranty?"

    audit = client.get("/api/v1/audit-log", headers=key).json()["entries"]
    actions = {e["action"] for e in audit}
    assert {"workspace.created", "api_key.created", "document.ingested",
            "feedback.recorded"} <= actions


def test_document_management_lifecycle():
    _, key = _make_workspace("Docs Co")
    created = client.post("/api/v1/documents", headers=key, json={
        "title": "Handbook", "text": "The handbook explains onboarding steps."}).json()
    docs = client.get("/api/v1/documents", headers=key).json()
    assert docs["count"] == 1 and docs["documents"][0]["title"] == "Handbook"
    assert client.delete(f"/api/v1/documents/{created['doc_id']}",
                         headers=key).status_code == 200
    assert client.get("/api/v1/documents", headers=key).json()["count"] == 0
    assert client.delete(f"/api/v1/documents/{created['doc_id']}",
                         headers=key).status_code == 404


def test_api_key_revocation():
    _, admin = _make_workspace("Keys Co")
    created = client.post("/api/v1/api-keys", headers=admin,
                          json={"name": "temp", "scopes": ["read", "chat"]}).json()
    temp = {"X-API-Key": created["api_key"]}
    assert client.get("/api/v1/workspace", headers=temp).status_code == 200
    # Raw key is never listed back — only its prefix.
    listed = client.get("/api/v1/api-keys", headers=admin).json()["api_keys"]
    assert all(created["api_key"] not in str(k) for k in listed)
    assert client.delete(f"/api/v1/api-keys/{created['key']['id']}",
                         headers=admin).status_code == 200
    assert client.get("/api/v1/workspace", headers=temp).status_code == 401


def test_rate_limit_is_per_api_key(monkeypatch):
    monkeypatch.setitem(PLANS["starter"], "rate_limit_per_minute", 3)
    _, key_a = _make_workspace("Limited A")
    _, key_b = _make_workspace("Limited B")
    codes_a = [client.get("/api/v1/workspace", headers=key_a).status_code
               for _ in range(5)]
    assert 429 in codes_a, codes_a
    limited = client.get("/api/v1/workspace", headers=key_a)
    assert limited.status_code == 429
    assert limited.headers.get("Retry-After") == "60"
    # A different key has its own bucket and is unaffected.
    assert client.get("/api/v1/workspace", headers=key_b).status_code == 200


def test_plans_endpoint():
    plans = client.get("/api/v1/plans").json()["plans"]
    assert set(plans) == {"starter", "growth", "scale"}
    assert plans["growth"]["price_usd_month"] == 149


def test_demo_workspace_seeded():
    docs = client.get("/api/v1/documents", headers=DEMO).json()
    titles = {d["title"] for d in docs["documents"]}
    assert "Returns & refunds policy" in titles
    chat = client.post("/api/v1/chat", headers=DEMO,
                       json={"question": "What is your returns policy?"}).json()
    assert chat["citations"] and "30 days" in chat["answer"]


def test_demo_session_returns_generated_key():
    r = client.get("/api/v1/demo-session")
    assert r.status_code == 200
    assert r.json()["api_key"] == settings.demo_api_key
    assert settings.demo_api_key.startswith("dm_demo_")
    assert len(settings.demo_api_key) > 20
