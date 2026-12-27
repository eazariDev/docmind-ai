#!/usr/bin/env bash
# DocMind AI — 60-second API demo (server must be running: make dev)
set -euo pipefail
BASE="${BASE:-http://localhost:8000}"
KEY="${DOCMIND_API_KEY:-$(curl -s "$BASE/api/v1/demo-session" | python3 -c 'import sys,json;print(json.load(sys.stdin)["api_key"])')}"
AUTH=(-H "X-API-Key: $KEY" -H "Content-Type: application/json")

echo "== Health =="
curl -s "$BASE/health"; echo
echo "== Workspace =="
curl -s "${AUTH[@]}" "$BASE/api/v1/workspace"; echo
echo "== Ingest a document =="
curl -s "${AUTH[@]}" -X POST "$BASE/api/v1/documents" -d '{
  "title": "Warranty policy",
  "text": "Every product includes a two year warranty covering manufacturing defects. Warranty claims are resolved within ten business days."}'; echo
echo "== Ask (cited answer) =="
curl -s "${AUTH[@]}" -X POST "$BASE/api/v1/chat" \
  -d '{"question": "How long is the warranty and how fast are claims resolved?"}'; echo
echo "== Ask the agent to calculate =="
curl -s "${AUTH[@]}" -X POST "$BASE/api/v1/chat" \
  -d '{"question": "What is 12 * (3 + 4)?"}'; echo
echo "== Streaming (SSE) =="
curl -sN "${AUTH[@]}" -X POST "$BASE/api/v1/chat/stream" \
  -d '{"question": "What is your returns policy?"}' | head -20
echo "== Analytics =="
curl -s "${AUTH[@]}" "$BASE/api/v1/analytics"; echo
echo "== Audit log (latest) =="
curl -s "${AUTH[@]}" "$BASE/api/v1/audit-log?limit=5"; echo
