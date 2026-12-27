# DocMind AI — deployment notes

## Local demo (30 seconds)

```bash
make install && make dev     # http://localhost:8000 — demo data + key prefilled
```

## Docker

```bash
docker build -t docmind-ai .
docker run -p 8000:8000 docmind-ai
# or full stack (API + Redis + Postgres/pgvector):
docker compose up --build
```

The image runs as a non-root user and ships a `/health` healthcheck.

## Production checklist

1. **Turn demo mode off** and set a bootstrap secret:
   `DOCMIND_DEMO_MODE=false`, `DOCMIND_BOOTSTRAP_API_KEY=<long random>`,
   `DOCMIND_ENV=prod`. Workspace creation then requires the bootstrap key.
2. **LLM/embeddings**: set `DOCMIND_OPENAI_API_KEY` (any OpenAI-compatible
   provider) for hosted embeddings; wire chat synthesis in `app/agent.py`
   where the planner is documented.
3. **Persistence**: the demo store/platform are in-memory behind interfaces.
   For production, implement `PgVectorStore` (schema in `app/store.py`,
   compose already provides pgvector) and move `app/platform.py` tables
   (workspaces, api_keys, conversations, messages, usage_events, audit_log)
   to Postgres. Set `DOCMIND_DATABASE_URL` / `DOCMIND_REDIS_URL`.
4. **TLS & proxy**: terminate TLS at your reverse proxy; the app itself is
   plain HTTP on port 8000. Keep API keys out of URLs except the widget's
   chat-scoped key.
5. **Scaling**: the API is stateless apart from the in-memory demo stores;
   with Postgres/Redis backing it scales horizontally behind a load balancer.
   Rate limiting is per API key in-process — move counters to Redis when
   running multiple replicas.
6. **Observability**: structured JSON logs with request IDs go to stdout;
   `/health` for probes, `/metrics` + `/api/v1/analytics` for product usage.

## Configuration

See `.env.example`. Legacy `RAG_*` variables for the LLM/Redis/database
settings are still honoured; new deployments should use `DOCMIND_*`.
