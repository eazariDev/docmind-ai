#!/usr/bin/env python3
"""DocMind AI latency benchmark — measures real timings, prints a report.

Runs in-process via FastAPI's TestClient by default (no server needed), or
against a running deployment with --base-url. Numbers are whatever this
machine actually achieves; paste them into docs/CASE_STUDY.md verbatim.

Usage:
    python scripts/benchmark.py                 # in-process, offline embedder
    python scripts/benchmark.py --rounds 50
    python scripts/benchmark.py --base-url http://localhost:8000 --api-key dm_live_…
"""
from __future__ import annotations

import argparse
import json
import logging
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

QUESTIONS = [
    "What is your returns and refund policy?",
    "How long does shipping take and what does it cost?",
    "Which payment methods do you accept?",
    "How do I reset my password?",
    "What is 12 * (3 + 4)?",
]


def pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round(p / 100 * (len(ordered) - 1))))
    return ordered[idx]


def summarise(name: str, values: list[float]) -> dict:
    return {"operation": name, "n": len(values),
            "mean_ms": round(statistics.mean(values), 2),
            "p50_ms": round(pct(values, 50), 2),
            "p95_ms": round(pct(values, 95), 2),
            "max_ms": round(max(values), 2)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=30)
    parser.add_argument("--base-url", default="")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--json", action="store_true", help="emit JSON only")
    args = parser.parse_args()

    logging.disable(logging.CRITICAL)  # keep the report readable
    if args.base_url:
        import httpx
        client = httpx.Client(base_url=args.base_url, timeout=30)
        key = args.api_key
    else:
        from fastapi.testclient import TestClient

        from app.config import settings
        from app.main import app
        client = TestClient(app)
        key = args.api_key or settings.demo_api_key
    headers = {"X-API-Key": key}

    # Ingestion throughput: fresh workspace documents of ~2 KB each.
    doc = ("Support handbook section. " * 80)
    ingest_ms: list[float] = []
    for i in range(min(args.rounds, 20)):
        start = time.perf_counter()
        r = client.post("/api/v1/documents", headers=headers,
                        json={"title": f"Benchmark doc {i}", "text": doc})
        r.raise_for_status()
        ingest_ms.append((time.perf_counter() - start) * 1000)

    chat_ms: list[float] = []
    for i in range(args.rounds):  # unique suffix defeats the answer cache
        q = QUESTIONS[i % len(QUESTIONS)] + f" (ref {i})"
        start = time.perf_counter()
        r = client.post("/api/v1/chat", headers=headers, json={"question": q})
        r.raise_for_status()
        chat_ms.append((time.perf_counter() - start) * 1000)

    search_ms: list[float] = []
    for _ in range(args.rounds):
        start = time.perf_counter()
        r = client.get("/api/v1/search", headers=headers,
                       params={"q": "refund shipping payment password"})
        r.raise_for_status()
        search_ms.append((time.perf_counter() - start) * 1000)

    rows = [summarise("POST /api/v1/documents (~2 KB)", ingest_ms),
            summarise("POST /api/v1/chat (uncached)", chat_ms),
            summarise("GET /api/v1/search", search_ms)]
    if args.json:
        print(json.dumps({"benchmark": rows}, indent=2))
        return
    print("| Operation | n | mean | p50 | p95 | max |")
    print("|---|---:|---:|---:|---:|---:|")
    for row in rows:
        print(f"| {row['operation']} | {row['n']} | {row['mean_ms']} ms | "
              f"{row['p50_ms']} ms | {row['p95_ms']} ms | {row['max_ms']} ms |")


if __name__ == "__main__":
    main()
