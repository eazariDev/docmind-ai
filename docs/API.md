# DocMind AI — API guide

Base URL (local): `http://localhost:8000` · Interactive docs: `/docs`

## Authentication

Every `/api/v1/*` endpoint (except `GET /api/v1/plans`) needs an API key:

```bash
curl -H "X-API-Key: dm_live_…" http://localhost:8000/api/v1/workspace
# or:  -H "Authorization: Bearer dm_live_…"
```

- Keys are **hashed at rest** (SHA-256), shown **once** at creation, and carry
  scopes: `read` (documents/search/analytics/history), `chat` (chat/feedback),
  `admin` (ingest/delete documents, manage keys, audit log; implies all).
- Use a **chat-scoped** key in the public website widget.
- Rate limits are **per API key**, by plan (Starter 60/min, Growth 300/min,
  Scale 1,200/min). Responses carry `X-RateLimit-Limit` /
  `X-RateLimit-Remaining`; excess returns `429` with `Retry-After: 60`.
- Demo mode: per-process generated key from `GET /api/v1/demo-session` (admin, demo workspace).
  Disable with `DOCMIND_DEMO_MODE=false` in production.

## Endpoints

| Method & path | Scope | Purpose |
|---|---|---|
| `GET /health` | — | Liveness, version, store/embedder info |
| `GET /api/v1/plans` | — | Plan catalogue (price, limits) |
| `GET /api/v1/workspace` | any | Current workspace + plan |
| `POST /api/v1/workspaces` | bootstrap/demo-admin | Create workspace + first admin key |
| `GET /api/v1/api-keys` | admin | List keys (prefixes only) |
| `POST /api/v1/api-keys` | admin | Create key `{name, scopes}` → raw key once |
| `DELETE /api/v1/api-keys/{id}` | admin | Revoke key |
| `POST /api/v1/documents` | admin | Ingest `{title, text}` → chunk/embed/store |
| `GET /api/v1/documents` | read | List workspace documents |
| `DELETE /api/v1/documents/{id}` | admin | Delete document + chunks |
| `GET /api/v1/search?q=&top_k=` | read | Semantic search with scores |
| `POST /api/v1/chat` | chat | Cited answer; `{question, top_k?, conversation_id?}` |
| `POST /api/v1/chat/stream` | chat | SSE: conversation → tool → token → citations → done |
| `GET /api/v1/conversations` | read | Recent conversations |
| `GET /api/v1/conversations/{id}` | read | Full message history |
| `POST /api/v1/messages/{id}/feedback` | chat | `{rating: "up" \| "down"}` |
| `GET /api/v1/analytics` | read | Totals, satisfaction, latency, 7-day series, top questions |
| `GET /api/v1/audit-log` | admin | Admin-action audit trail |

Legacy paths (`/documents`, `/chat`, `/chat/stream`, `/search`, `/metrics`)
remain as aliases of the same handlers.

### Chat response

```json
{
  "answer": "Based on “Returns & refunds policy”: Customers may return …",
  "citations": [{"doc_id": "…", "title": "Returns & refunds policy",
                 "chunk_id": "…", "score": 0.42, "snippet": "…"}],
  "tool_calls": [{"tool": "search_docs", "input": "…", "output": "4 chunks"}],
  "conversation_id": "…", "message_id": "…",
  "workspace_id": "demo", "cached": false, "latency_ms": 5.9
}
```

Pass `conversation_id` back to continue a conversation; send feedback against
`message_id`. Errors are JSON `{"detail": "…"}` with 401 (bad/missing key),
403 (scope), 404 (not in this workspace), 422 (validation), 429 (rate limit).

## Embed the widget

```html
<script src="https://your-docmind-host/static/widget.js"
        data-docmind-key="dm_live_…" async></script>
```

Or iframe `https://your-docmind-host/widget?key=dm_live_…` directly.
