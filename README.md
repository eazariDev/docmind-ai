# DocMind AI

**Support & knowledge assistant platform for businesses** — turn help-centre
articles, policies and product docs into a chat assistant that answers with
citations, scoped per workspace, with API keys, analytics and an embeddable
widget. Built by **Erfan Azari** (Backend & AI Engineer) as a portfolio product:
presented like a client deployment, with honest labelling — demo data is sample
data, pricing is example productised pricing, and every benchmark below is
measured with the included script. See [docs/CASE_STUDY.md](docs/CASE_STUDY.md).

![Python](https://img.shields.io/badge/Python-3.11%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688)
![Tests](https://img.shields.io/badge/pytest-21%20passing-brightgreen)
![Docker](https://img.shields.io/badge/Docker-compose-2496ED)
![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF)

## Try it in 30 seconds

```bash
make install && make dev
# http://localhost:8000        landing page + live chat (demo workspace)
# http://localhost:8000/admin  dashboard: analytics, documents, keys, audit
# http://localhost:8000/docs   OpenAPI documentation
```

No API key or network needed: demo mode seeds a sample workspace (returns,
shipping, billing, account policies) and a local demo key
(generated per process, fetched by the UI from `/api/v1/demo-session`). It runs fully offline
with local TF-IDF embeddings and extractive cited answers, and upgrades to any
OpenAI-compatible embeddings/LLM provider via environment variables.

Or with Docker (API + Redis + Postgres/pgvector):

```bash
docker compose up --build
```

## What it does

- **Cited RAG answers** — ingestion (sentence-aware chunking + overlap),
  embeddings abstraction, vector-store interface, retrieval with source chunks
  and scores on every answer.
- **Agent tool calling** — `search_docs` + `calculator` (safe AST eval, no
  `eval`); tool calls exposed in responses and streamed over SSE
  (conversation → tool → token → citations → done).
- **Multi-workspace tenancy** — documents, conversations, keys, analytics and
  audit entries are workspace-scoped; isolation is test-covered.
- **API keys & scopes** — SHA-256-hashed, shown once, `read`/`chat`/`admin`
  scopes, instant revocation, **per-key rate limits by plan**.
- **Conversation history + feedback** — persistent threads, thumbs up/down,
  satisfaction rate in analytics.
- **Usage analytics** — chat volume, 7-day series, top questions, latency,
  document/chunk counts; **audit log** of admin actions.
- **Product UI, zero CDN** — landing + chat, admin dashboard and embeddable
  widget, all served by the app itself (system fonts, hand-written CSS/JS).
- **Production basics** — structured JSON logs with request IDs, `/health`,
  `/metrics`, non-root Docker image with healthcheck, CI (lint + tests on
  Python 3.11/3.12 + Docker smoke), Makefile.

## Architecture

```mermaid
flowchart LR
    Visitor[Website visitor] -->|widget.js| Widget[Chat widget]
    Admin[Business admin] --> Dash[Admin dashboard]
    Widget --> API[FastAPI async API]
    Dash --> API
    Client[API client] -->|X-API-Key| API
    API --> MW[Middleware: request-id, JSON logs, per-key rate limit]
    API --> Auth[API-key auth + scopes]
    Auth --> Platform[Platform: workspaces, keys,<br/>conversations, feedback, analytics, audit]
    API --> Ingest[Ingestion: chunk + overlap]
    Ingest --> Emb[Embeddings abstraction]
    Emb -->|default| TFIDF[Local TF-IDF, no key]
    Emb -->|DOCMIND_OPENAI_API_KEY| OAI[OpenAI-compatible API]
    Ingest --> Store[Vector store, workspace-scoped]
    Store -->|default| Mem[In-memory]
    Store -->|production| PG[(Postgres + pgvector)]
    API --> Agent[Agent loop]
    Agent -->|tool| Search[search_docs]
    Agent -->|tool| Calc[calculator, safe AST eval]
    Search --> Store
    Agent --> Cache[Cache abstraction]
    Cache -->|default| MemC[In-memory TTL]
    Cache -->|DOCMIND_REDIS_URL| Redis[(Redis)]
```

## Pricing (example productised tiers)

| | Starter | Growth | Scale |
|---|---:|---:|---:|
| Price | $49/mo | $149/mo | $399/mo |
| Workspaces | 1 | 5 | 25 |
| Documents | 200 | 2,000 | 20,000 |
| Chats / month | 2,000 | 20,000 | 200,000 |
| Rate limit | 60/min | 300/min | 1,200/min |

Plans are enforced in code (`app/platform.py` → `PLANS`, `GET /api/v1/plans`).
Self-hosting and custom integration available — that's the service behind
this portfolio piece.

## API in 60 seconds

```bash
KEY=$(curl -s localhost:8000/api/v1/demo-session | python3 -c 'import sys,json;print(json.load(sys.stdin)["api_key"])')  # per-process demo key

curl -H "X-API-Key: $KEY" localhost:8000/api/v1/workspace

curl -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -X POST localhost:8000/api/v1/documents -d '{
    "title": "Warranty policy",
    "text": "Every product includes a two year warranty covering manufacturing defects."}'

curl -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -X POST localhost:8000/api/v1/chat \
  -d '{"question": "How long is the warranty?"}'
# → answer + citations + tool_calls + conversation_id + message_id

curl -N -H "X-API-Key: $KEY" -H 'Content-Type: application/json' \
  -X POST localhost:8000/api/v1/chat/stream \
  -d '{"question": "What is your returns policy?"}'

curl -H "X-API-Key: $KEY" localhost:8000/api/v1/analytics
bash scripts/demo.sh   # full walkthrough
```

Full reference: [docs/API.md](docs/API.md). Embed the widget anywhere:

```html
<script src="https://your-docmind-host/static/widget.js"
        data-docmind-key="dm_live_…" async></script>
```

## Measured performance

In-process (FastAPI TestClient), offline embedder, `make bench`
(`scripts/benchmark.py --rounds 50`, 2026-12-27). A hosted LLM adds its own
latency on top; these numbers are this codebase's overhead.

| Operation | n | mean | p50 | p95 | max |
|---|---:|---:|---:|---:|---:|
| POST /api/v1/documents (~2 KB) | 20 | 4.98 ms | 4.19 ms | 5.65 ms | 21.51 ms |
| POST /api/v1/chat (uncached) | 50 | 12.18 ms | 11.24 ms | 18.93 ms | 28.39 ms |
| GET /api/v1/search | 50 | 11.52 ms | 10.77 ms | 20.07 ms | 29.91 ms |

## Tests

```bash
make test    # 21 tests
make lint    # ruff
```

Covers auth + scope enforcement, **tenancy isolation** (documents/search/
citations/conversations), conversation history, feedback, analytics, audit
log, document lifecycle, key revocation, per-key rate limiting, cited chat,
calculator routing, SSE streaming, UI routes, chunking and embedding similarity.

## Design decisions

- **Offline-first**: TF-IDF hashed embeddings + extractive synthesis mean the
  demo, tests, CI and benchmarks never depend on a paid API key — while the
  abstraction boundaries are exactly where a real LLM plugs in.
- **Tenancy in the data layer**: every chunk/conversation/key carries a
  `workspace_id` and every query is scoped; cross-tenant access returns 404,
  not data.
- **Keys hashed, scoped, revocable**: raw keys exist only in the creation
  response; listings show prefixes.
- **Citations and tool calls are first-class response fields**, not prompt
  decoration — clients can render sources and audit grounding.
- **Interfaces over implementations**: vector store, cache and platform data
  sit behind small contracts; in-memory for demo/CI, Postgres/pgvector/Redis
  for production ([docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)).

## Project layout

```
app/
  main.py            # FastAPI app: UI routes, API v1, SSE, middleware
  platform.py        # workspaces, API keys, conversations, feedback,
                     #   analytics, audit log, plan catalogue
  agent.py           # tool-calling loop (search_docs, calculator)
  ingest.py          # chunking + ingestion pipeline
  embeddings.py      # TF-IDF local / OpenAI-compatible
  store.py           # workspace-scoped vector store, pgvector sketch
  seed.py            # labelled demo workspace documents
  cache.py  config.py  logging_config.py
  static/            # landing, admin dashboard, widget (no CDN)
tests/               # API, platform/tenancy and unit tests (21)
scripts/             # benchmark.py, demo.sh
docs/                # CASE_STUDY.md, API.md, DEPLOYMENT.md, screenshots
.github/workflows/   # CI: lint, tests 3.11/3.12, Docker smoke
Makefile  Dockerfile  docker-compose.yml  pyproject.toml
```

## Roadmap

Postgres/pgvector + Redis backing stores, hosted-LLM synthesis with streaming
tool calls, hybrid BM25+vector search with reranking, dashboard SSO, billing
integration, OpenTelemetry traces, groundedness eval harness.

## Author

Erfan Azari — Backend & AI Engineer (Python/FastAPI/Django, LLM/RAG agents,
React/TypeScript). GitHub: eazariDev · LinkedIn: eazaridev ·
Telegram: @erfan_azarii — available for remote AI/backend work at $20/hr.
