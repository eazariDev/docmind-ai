# Case study — DocMind AI

> **Honesty note.** DocMind AI is a **portfolio product** built by Erfan Azari to
> demonstrate production-grade AI backend engineering. It is presented the way a
> client deployment would be — product name, pricing, dashboard, tenancy — but it
> has **no paying customers, no client logos and no testimonials**, and none are
> claimed anywhere in this repository. The demo workspace contains clearly
> labelled sample data. Every metric below was actually measured with the
> included benchmark script; reproduce them with `make bench`.

## The problem

Businesses sit on exactly the knowledge their customers keep asking about —
returns policies, shipping rules, billing terms, product manuals — while support
teams answer the same questions repeatedly. Generic chatbots make this worse:
they answer confidently without sources, cannot be scoped per customer or
department, and give operators no visibility into quality or usage.

A deployable support assistant therefore needs more than an LLM call:

1. **Grounded answers** — retrieval over the business's own documents, with
   citations a human can audit.
2. **Tenancy & access control** — isolated workspaces, scoped API keys and
   rate limits, so one customer's data and traffic never leak into another's.
3. **Operability** — conversation history, feedback, usage analytics and an
   audit log, so quality can be measured and improved.
4. **Embeddability** — a widget for the customer's website plus a clean API.

## The solution

DocMind AI is an async FastAPI platform implementing all four:

- **Ingestion pipeline** — sentence-aware chunking with overlap → embeddings
  (local TF-IDF by default, any OpenAI-compatible provider via env) → vector
  store interface (in-memory for demo/CI, Postgres + pgvector in production).
- **Agent loop with tool calling** — questions route to `search_docs` (RAG
  retrieval with citations) or `calculator` (safe AST evaluation); every tool
  call is exposed in the response and streamed over SSE.
- **Multi-workspace tenancy** — documents, conversations, keys, analytics and
  audit entries are workspace-scoped; isolation is covered by tests
  (tenant B cannot see tenant A's documents, search hits, citations or
  conversations).
- **API keys** — SHA-256-hashed at rest, shown once, `read`/`chat`/`admin`
  scopes, instant revocation, per-key rate limiting by plan with
  `X-RateLimit-*` headers.
- **Product UI with zero external dependencies** — landing page with live chat,
  admin dashboard (usage stats, 7-day chart, top questions, document/key
  management, audit log) and an embeddable widget; all served by the app
  itself, no CDN.
- **Offline-first demo** — the whole product, including tests and benchmarks,
  runs with no API key and no network, then upgrades to a real LLM provider
  through configuration only.

## Measured results (demo benchmarks)

Measured 2026-12-27 on the development machine, in-process via FastAPI
TestClient, offline TF-IDF embedder, `python scripts/benchmark.py --rounds 50`.
These numbers describe this codebase's overhead only — a hosted LLM provider
would add its own network/model latency on top.

| Operation | n | mean | p50 | p95 | max |
|---|---:|---:|---:|---:|---:|
| POST /api/v1/documents (~2 KB) | 20 | 4.98 ms | 4.19 ms | 5.65 ms | 21.51 ms |
| POST /api/v1/chat (uncached) | 50 | 12.18 ms | 11.24 ms | 18.93 ms | 28.39 ms |
| GET /api/v1/search | 50 | 11.52 ms | 10.77 ms | 20.07 ms | 29.91 ms |

Engineering quality signals, also verifiable in-repo:

- **21 automated tests** covering auth, scope enforcement, tenancy isolation,
  conversation history, feedback, analytics, audit log, document lifecycle,
  key revocation, per-key rate limiting, citations, SSE streaming and UI routes.
- **CI** (GitHub Actions): lint + tests on Python 3.11/3.12, benchmark smoke,
  Docker image build + container health/UI smoke test.
- **Security basics**: hashed API keys, scope checks on every route,
  workspace-scoped queries, AST-whitelisted calculator (no `eval`),
  non-root Docker user, structured JSON logs with request IDs.

## What a client deployment would add

The interfaces are deliberately production-shaped. A paid deployment would
typically add: Postgres/pgvector + Redis backing stores, a hosted LLM for
answer synthesis, SSO for the dashboard, billing integration for the plans,
OpenTelemetry tracing, and an answer-quality eval harness — each behind the
abstractions already present (`store.py`, `cache.py`, `embeddings.py`,
`platform.py`).

## Try it

```bash
make install && make dev     # http://localhost:8000  (demo key prefilled in UI)
make test                    # 21 tests
make bench                   # reproduce the table above
bash scripts/demo.sh         # curl walkthrough (server running)
```
