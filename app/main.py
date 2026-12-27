"""DocMind AI — support & knowledge assistant platform for businesses.

Product surface
---------------
* Web UI:  ``/`` landing + chat, ``/admin`` dashboard, ``/widget`` embeddable chat
* API v1:  ``/api/v1/*`` — API-key auth, multi-workspace tenancy, documents,
  chat (with conversation history + citations), feedback, analytics, audit log
* Legacy:  ``/documents`` ``/chat`` ``/chat/stream`` ``/search`` ``/metrics``
  (same handlers, kept for compatibility)

Auth: ``X-API-Key: dm_live_…`` or ``Authorization: Bearer dm_live_…``.
In demo mode a demo workspace is seeded and the local demo key
(``DOCMIND_DEMO_API_KEY``) works out of the box — disable demo mode in prod.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import secrets
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import RagAgent
from .cache import get_cache
from .config import settings
from .embeddings import TfidfEmbedder, get_embedder
from .ingest import ingest_document
from .logging_config import new_request_id, setup_logging
from .platform import PLANS, ApiKey, Platform, Workspace
from .seed import DEMO_DOCUMENTS, DEMO_WORKSPACE_ID, DEMO_WORKSPACE_NAME
from .store import InMemoryStore

setup_logging()
log = logging.getLogger("docmind")
STATIC = Path(__file__).parent / "static"

app = FastAPI(
    title=settings.app_name, version=settings.version,
    description=f"{settings.tagline}. API-key auth, multi-workspace tenancy, "
                "cited RAG answers, agent tool calling, SSE streaming, "
                "usage analytics and audit log. Runs offline by default.")

store = InMemoryStore()
embedder = get_embedder()
agent = RagAgent(store, embedder)
cache = get_cache(settings.redis_url)
platform = Platform()
_metrics = {"requests": 0, "documents_ingested": 0, "chats": 0, "started_at": time.time()}
_hits: dict[str, deque] = defaultdict(deque)


def _seed_demo() -> None:
    if not settings.demo_mode or DEMO_WORKSPACE_ID in platform.workspaces:
        return
    if not settings.demo_api_key:  # per-process generated demo key
        settings.demo_api_key = f"dm_demo_{secrets.token_urlsafe(24)}"
    platform.create_workspace(DEMO_WORKSPACE_NAME, plan="growth",
                              workspace_id=DEMO_WORKSPACE_ID)
    platform.create_api_key(DEMO_WORKSPACE_ID, name="demo-admin",
                            scopes=("read", "chat", "admin"),
                            raw_key=settings.demo_api_key)
    if isinstance(embedder, TfidfEmbedder):  # offline seed; no network calls
        async def _ingest_all() -> None:
            for title, text in DEMO_DOCUMENTS:
                await ingest_document(store, embedder, title, text,
                                      workspace_id=DEMO_WORKSPACE_ID)
        asyncio.run(_ingest_all())


_seed_demo()


# --------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------
class Auth:
    def __init__(self, workspace: Workspace, key: ApiKey) -> None:
        self.workspace, self.key = workspace, key

    def require(self, scope: str) -> None:
        if scope not in self.key.scopes and "admin" not in self.key.scopes:
            raise HTTPException(403, f"API key lacks '{scope}' scope")


def _raw_key(request: Request) -> str | None:
    header = request.headers.get("x-api-key")
    if header:
        return header
    auth = request.headers.get("authorization", "")
    return auth[7:] if auth.lower().startswith("bearer ") else None


async def require_auth(request: Request) -> Auth:
    found = platform.authenticate(_raw_key(request))
    if found is None:
        raise HTTPException(401, "missing or invalid API key "
                                 "(send X-API-Key or Authorization: Bearer)")
    workspace, key = found
    return Auth(workspace, key)


# --------------------------------------------------------------------------
# Middleware: request-id, JSON logs, per-API-key rate limiting
# --------------------------------------------------------------------------
@app.middleware("http")
async def observability_and_rate_limit(request: Request, call_next):
    rid = new_request_id()
    _metrics["requests"] += 1
    raw = _raw_key(request)
    if raw:  # per-key bucket + plan limit
        bucket = "key:" + hashlib.sha256(raw.strip().encode()).hexdigest()[:16]
        found = platform.authenticate(raw)
        limit = (PLANS[found[0].plan]["rate_limit_per_minute"] if found
                 else settings.rate_limit_per_minute)
    else:    # anonymous (UI/health): per-IP bucket
        bucket = "ip:" + (request.client.host if request.client else "unknown")
        limit = settings.rate_limit_per_minute
    now = time.time()
    window = _hits[bucket]
    while window and window[0] < now - 60:
        window.popleft()
    if len(window) >= limit:
        return JSONResponse({"detail": "rate limit exceeded for this API key"},
                            status_code=429,
                            headers={"X-Request-ID": rid, "Retry-After": "60",
                                     "X-RateLimit-Limit": str(limit)})
    window.append(now)
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(max(0, limit - len(window)))
    log.info("%s %s -> %s in %.1fms", request.method, request.url.path,
             response.status_code, (time.perf_counter() - started) * 1000)
    return response


AuthDep = Annotated[Auth, Depends(require_auth)]


# --------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------
class DocumentIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1)


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(default=4, ge=1, le=10)
    conversation_id: str | None = None


class WorkspaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    plan: str = "starter"


class ApiKeyIn(BaseModel):
    name: str = Field(default="default", max_length=80)
    scopes: list[str] = Field(default_factory=lambda: ["read", "chat"])


class FeedbackIn(BaseModel):
    rating: str = Field(pattern="^(up|down)$")


# --------------------------------------------------------------------------
# Web UI (no external CDN — everything served by this app)
# --------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
async def landing():
    return FileResponse(STATIC / "index.html")


@app.get("/admin", include_in_schema=False)
async def admin_ui():
    return FileResponse(STATIC / "admin.html")


@app.get("/widget", include_in_schema=False)
async def widget_ui():
    return FileResponse(STATIC / "widget.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


# --------------------------------------------------------------------------
# Health / metrics / plans
# --------------------------------------------------------------------------
@app.get("/health")
async def health():
    return {"status": "ok", "product": settings.app_name, "version": settings.version,
            "env": settings.env, "demo_mode": settings.demo_mode,
            "store": await store.stats(), "embedder": type(embedder).__name__}


@app.get("/metrics")
@app.get("/api/v1/metrics")
async def metrics():
    return {**_metrics, "uptime_seconds": round(time.time() - _metrics["started_at"], 1),
            "store": await store.stats(),
            "workspaces": len(platform.workspaces)}


@app.get("/api/v1/demo-session")
async def demo_session():
    """Demo mode only: hand the browser UI its per-process demo key."""
    if not settings.demo_mode:
        raise HTTPException(404, "demo mode is disabled")
    return {"demo_mode": True, "api_key": settings.demo_api_key}


@app.get("/api/v1/plans")
async def plans():
    return {"plans": PLANS}


@app.get("/api/v1/workspace")
async def my_workspace(auth: AuthDep):
    return auth.workspace.public()


# --------------------------------------------------------------------------
# Workspaces & API keys (admin)
# --------------------------------------------------------------------------
@app.post("/api/v1/workspaces", status_code=201)
async def create_workspace(body: WorkspaceIn, request: Request):
    """Create a workspace + its first admin API key (shown once).

    Authorised by the bootstrap key (production) or, in demo mode, the demo
    admin key — so evaluators can try tenancy without extra setup."""
    raw = _raw_key(request)
    bootstrap_ok = bool(settings.bootstrap_api_key) and raw == settings.bootstrap_api_key
    demo_admin_ok = False
    if settings.demo_mode and raw:
        found = platform.authenticate(raw)
        demo_admin_ok = bool(found and "admin" in found[1].scopes)
    if not (bootstrap_ok or demo_admin_ok):
        raise HTTPException(401, "workspace creation requires the bootstrap key "
                                 "(or the demo admin key in demo mode)")
    if body.plan not in PLANS:
        raise HTTPException(422, f"unknown plan; choose one of {sorted(PLANS)}")
    ws = platform.create_workspace(body.name, plan=body.plan)
    key, raw_key = platform.create_api_key(ws.id, name="admin",
                                           scopes=("read", "chat", "admin"))
    return {"workspace": ws.public(), "api_key": raw_key, "key": key.public(),
            "note": "Store this API key now — it is shown only once."}


@app.get("/api/v1/api-keys")
async def list_api_keys(auth: AuthDep):
    auth.require("admin")
    return {"api_keys": [k.public() for k in platform.list_api_keys(auth.workspace.id)]}


@app.post("/api/v1/api-keys", status_code=201)
async def create_api_key(body: ApiKeyIn, auth: AuthDep):
    auth.require("admin")
    scopes = tuple(s for s in body.scopes if s in ("read", "chat", "admin"))
    if not scopes:
        raise HTTPException(422, "scopes must include read, chat and/or admin")
    key, raw_key = platform.create_api_key(auth.workspace.id, name=body.name,
                                           scopes=scopes)
    return {"api_key": raw_key, "key": key.public(),
            "note": "Store this API key now — it is shown only once."}


@app.delete("/api/v1/api-keys/{key_id}")
async def revoke_api_key(key_id: str, auth: AuthDep):
    auth.require("admin")
    if not platform.revoke_api_key(auth.workspace.id, key_id):
        raise HTTPException(404, "API key not found in this workspace")
    return {"revoked": key_id}


# --------------------------------------------------------------------------
# Documents
# --------------------------------------------------------------------------
@app.post("/documents", status_code=201)
@app.post("/api/v1/documents", status_code=201)
async def create_document(doc: DocumentIn, auth: AuthDep):
    auth.require("admin")
    result = await ingest_document(store, embedder, doc.title, doc.text,
                                   workspace_id=auth.workspace.id)
    _metrics["documents_ingested"] += 1
    platform.record_usage(auth.workspace.id, "document.ingested",
                          api_key_id=auth.key.id, detail=doc.title)
    platform.log_audit(auth.workspace.id, "document.ingested",
                       {"doc_id": result["doc_id"], "title": doc.title,
                        "chunks": result["chunks"]}, actor=auth.key.id)
    return result


@app.get("/api/v1/documents")
async def list_documents(auth: AuthDep):
    auth.require("read")
    docs = await store.list_documents(auth.workspace.id)
    return {"documents": docs, "count": len(docs)}


@app.delete("/api/v1/documents/{doc_id}")
async def delete_document(doc_id: str, auth: AuthDep):
    auth.require("admin")
    if not await store.delete_document(auth.workspace.id, doc_id):
        raise HTTPException(404, "document not found in this workspace")
    platform.log_audit(auth.workspace.id, "document.deleted",
                       {"doc_id": doc_id}, actor=auth.key.id)
    return {"deleted": doc_id}


@app.get("/search")
@app.get("/api/v1/search")
async def search(auth: AuthDep, q: str, top_k: int = 4):
    auth.require("read")
    vec = (await embedder.embed([q]))[0]
    hits = await store.search(vec, top_k=top_k, workspace_id=auth.workspace.id)
    platform.record_usage(auth.workspace.id, "search", api_key_id=auth.key.id, detail=q)
    return {"query": q, "workspace_id": auth.workspace.id, "results": [
        {"doc_id": h.chunk.doc_id, "title": h.chunk.title,
         "score": round(h.score, 4), "snippet": h.chunk.text[:240]} for h in hits]}


# --------------------------------------------------------------------------
# Chat (+ conversation history, feedback, streaming)
# --------------------------------------------------------------------------
@app.post("/chat")
@app.post("/api/v1/chat")
async def chat(body: ChatIn, auth: AuthDep):
    auth.require("chat")
    started = time.perf_counter()
    try:
        conv = platform.get_or_create_conversation(
            auth.workspace.id, body.conversation_id, body.question)
    except KeyError:
        raise HTTPException(404, "conversation not found in this workspace") from None
    platform.add_message(conv, "user", body.question)
    cache_key = f"chat:{auth.workspace.id}:{body.question.strip().lower()}"
    cached = await cache.get(cache_key)
    if cached and isinstance(cached, dict):
        payload, was_cached = dict(cached), True
    else:
        result = await agent.run(body.question, workspace_id=auth.workspace.id,
                                 top_k=body.top_k)
        payload = {"answer": result.answer, "citations": result.citations,
                   "tool_calls": result.tool_calls}
        await cache.set(cache_key, payload)
        was_cached = False
    latency = (time.perf_counter() - started) * 1000
    msg = platform.add_message(conv, "assistant", payload["answer"],
                               citations=payload["citations"], latency_ms=latency)
    _metrics["chats"] += 1
    platform.record_usage(auth.workspace.id, "chat", api_key_id=auth.key.id,
                          latency_ms=latency, detail=body.question)
    return {**payload, "cached": was_cached, "conversation_id": conv.id,
            "message_id": msg.id, "workspace_id": auth.workspace.id,
            "latency_ms": round(latency, 1)}


@app.post("/chat/stream")
@app.post("/api/v1/chat/stream")
async def chat_stream(body: ChatIn, auth: AuthDep):
    """SSE: conversation → tool events → answer tokens → citations → done."""
    auth.require("chat")
    try:
        conv = platform.get_or_create_conversation(
            auth.workspace.id, body.conversation_id, body.question)
    except KeyError:
        raise HTTPException(404, "conversation not found in this workspace") from None
    platform.add_message(conv, "user", body.question)

    async def events():
        started = time.perf_counter()
        yield f"event: conversation\ndata: {json.dumps({'conversation_id': conv.id})}\n\n"
        result = await agent.run(body.question, workspace_id=auth.workspace.id,
                                 top_k=body.top_k)
        for call in result.tool_calls:
            yield f"event: tool\ndata: {json.dumps(call)}\n\n"
        for word in result.answer.split(" "):
            yield f"event: token\ndata: {json.dumps(word + ' ')}\n\n"
            await asyncio.sleep(0.01)
        latency = (time.perf_counter() - started) * 1000
        msg = platform.add_message(conv, "assistant", result.answer,
                                   citations=result.citations, latency_ms=latency)
        platform.record_usage(auth.workspace.id, "chat", api_key_id=auth.key.id,
                              latency_ms=latency, detail=body.question)
        yield f"event: citations\ndata: {json.dumps(result.citations)}\n\n"
        yield f"event: done\ndata: {json.dumps({'message_id': msg.id})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


@app.get("/api/v1/conversations")
async def list_conversations(auth: AuthDep, limit: int = 50):
    auth.require("read")
    convs = platform.list_conversations(auth.workspace.id, limit=min(limit, 200))
    return {"conversations": [c.public() for c in convs], "count": len(convs)}


@app.get("/api/v1/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, auth: AuthDep):
    auth.require("read")
    conv = platform.conversations.get(conversation_id)
    if conv is None or conv.workspace_id != auth.workspace.id:
        raise HTTPException(404, "conversation not found in this workspace") from None
    return conv.public(with_messages=True)


@app.post("/api/v1/messages/{message_id}/feedback")
async def message_feedback(message_id: str, body: FeedbackIn,
                           auth: AuthDep):
    auth.require("chat")
    try:
        msg = platform.set_feedback(auth.workspace.id, message_id, body.rating)
    except KeyError:
        raise HTTPException(404, "message not found in this workspace") from None
    return {"message_id": msg.id, "feedback": msg.feedback}


# --------------------------------------------------------------------------
# Analytics & audit log
# --------------------------------------------------------------------------
@app.get("/api/v1/analytics")
async def analytics(auth: AuthDep):
    auth.require("read")
    stats = await store.stats(workspace_id=auth.workspace.id)
    return platform.analytics(auth.workspace.id, documents=stats["documents"],
                              chunks=stats["chunks"])


@app.get("/api/v1/audit-log")
async def audit_log(auth: AuthDep, limit: int = 100):
    auth.require("admin")
    return {"entries": platform.audit_log(auth.workspace.id, limit=min(limit, 500))}
