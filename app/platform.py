"""DocMind AI platform layer: workspaces (tenancy), API keys, conversations,
feedback, usage analytics and audit log.

In-memory implementation behind a small interface — the same contracts map
directly onto Postgres tables in production (workspaces, api_keys,
conversations, messages, usage_events, audit_log). API keys are never stored
in plaintext: only a SHA-256 hash + a display prefix are kept.
"""
from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field

# Plan catalogue — also rendered on the pricing section / dashboard.
PLANS: dict[str, dict] = {
    "starter": {"name": "Starter", "price_usd_month": 49, "rate_limit_per_minute": 60,
                "documents": 200, "chats_per_month": 2_000, "workspaces": 1},
    "growth": {"name": "Growth", "price_usd_month": 149, "rate_limit_per_minute": 300,
               "documents": 2_000, "chats_per_month": 20_000, "workspaces": 5},
    "scale": {"name": "Scale", "price_usd_month": 399, "rate_limit_per_minute": 1_200,
              "documents": 20_000, "chats_per_month": 200_000, "workspaces": 25},
}

SCOPES = ("read", "chat", "admin")


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_id() -> str:
    return uuid.uuid4().hex


@dataclass
class Workspace:
    id: str
    name: str
    plan: str = "starter"
    created_at: float = field(default_factory=time.time)

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, "plan": self.plan,
                "plan_details": PLANS[self.plan], "created_at": self.created_at}


@dataclass
class ApiKey:
    id: str
    workspace_id: str
    name: str
    prefix: str                 # e.g. "dm_live_ab12cd34" — safe to display
    key_hash: str               # sha256 of the full key; raw key shown once
    scopes: tuple[str, ...] = ("read", "chat")
    created_at: float = field(default_factory=time.time)
    last_used_at: float | None = None
    revoked: bool = False

    def public(self) -> dict:
        return {"id": self.id, "workspace_id": self.workspace_id, "name": self.name,
                "prefix": self.prefix + "…", "scopes": list(self.scopes),
                "created_at": self.created_at, "last_used_at": self.last_used_at,
                "revoked": self.revoked}


@dataclass
class Message:
    id: str
    conversation_id: str
    workspace_id: str
    role: str                   # "user" | "assistant"
    content: str
    citations: list = field(default_factory=list)
    feedback: str | None = None  # "up" | "down"
    latency_ms: float | None = None
    created_at: float = field(default_factory=time.time)

    def public(self) -> dict:
        return {"id": self.id, "conversation_id": self.conversation_id, "role": self.role,
                "content": self.content, "citations": self.citations,
                "feedback": self.feedback, "latency_ms": self.latency_ms,
                "created_at": self.created_at}


@dataclass
class Conversation:
    id: str
    workspace_id: str
    title: str = "New conversation"
    created_at: float = field(default_factory=time.time)
    messages: list[Message] = field(default_factory=list)

    def public(self, with_messages: bool = False) -> dict:
        out = {"id": self.id, "workspace_id": self.workspace_id, "title": self.title,
               "created_at": self.created_at, "message_count": len(self.messages)}
        if with_messages:
            out["messages"] = [m.public() for m in self.messages]
        return out


class Platform:
    """Tenancy + product data. One instance per process (demo/dev)."""

    def __init__(self) -> None:
        self.workspaces: dict[str, Workspace] = {}
        self.api_keys: dict[str, ApiKey] = {}          # by key_hash
        self.conversations: dict[str, Conversation] = {}
        self.messages: dict[str, Message] = {}
        self.usage: list[dict] = []                    # usage events
        self.audit: list[dict] = []                    # audit log entries

    # -- workspaces & keys -------------------------------------------------
    def create_workspace(self, name: str, plan: str = "starter",
                         workspace_id: str | None = None) -> Workspace:
        if plan not in PLANS:
            raise ValueError(f"unknown plan: {plan}")
        ws = Workspace(id=workspace_id or new_id(), name=name, plan=plan)
        self.workspaces[ws.id] = ws
        self.log_audit(ws.id, "workspace.created", {"name": name, "plan": plan})
        return ws

    def create_api_key(self, workspace_id: str, name: str = "default",
                       scopes: tuple[str, ...] = ("read", "chat"),
                       raw_key: str | None = None) -> tuple[ApiKey, str]:
        """Returns (record, raw_key). The raw key is shown to the caller once."""
        raw = raw_key or f"dm_live_{secrets.token_urlsafe(24)}"
        rec = ApiKey(id=new_id(), workspace_id=workspace_id, name=name,
                     prefix=raw[:14], key_hash=_hash_key(raw), scopes=tuple(scopes))
        self.api_keys[rec.key_hash] = rec
        self.log_audit(workspace_id, "api_key.created",
                       {"key_id": rec.id, "name": name, "scopes": list(scopes)})
        return rec, raw

    def authenticate(self, raw_key: str | None) -> tuple[Workspace, ApiKey] | None:
        if not raw_key:
            return None
        rec = self.api_keys.get(_hash_key(raw_key.strip()))
        if rec is None or rec.revoked:
            return None
        ws = self.workspaces.get(rec.workspace_id)
        if ws is None:
            return None
        rec.last_used_at = time.time()
        return ws, rec

    def list_api_keys(self, workspace_id: str) -> list[ApiKey]:
        return [k for k in self.api_keys.values() if k.workspace_id == workspace_id]

    def revoke_api_key(self, workspace_id: str, key_id: str) -> bool:
        for rec in self.api_keys.values():
            if rec.id == key_id and rec.workspace_id == workspace_id and not rec.revoked:
                rec.revoked = True
                self.log_audit(workspace_id, "api_key.revoked", {"key_id": key_id})
                return True
        return False

    # -- conversations & feedback ------------------------------------------
    def get_or_create_conversation(self, workspace_id: str,
                                   conversation_id: str | None,
                                   first_question: str = "") -> Conversation:
        if conversation_id:
            conv = self.conversations.get(conversation_id)
            if conv is not None and conv.workspace_id == workspace_id:
                return conv
            raise KeyError("conversation not found in this workspace")
        conv = Conversation(id=new_id(), workspace_id=workspace_id,
                            title=(first_question[:60] or "New conversation"))
        self.conversations[conv.id] = conv
        return conv

    def add_message(self, conv: Conversation, role: str, content: str,
                    citations: list | None = None,
                    latency_ms: float | None = None) -> Message:
        msg = Message(id=new_id(), conversation_id=conv.id,
                      workspace_id=conv.workspace_id, role=role, content=content,
                      citations=citations or [], latency_ms=latency_ms)
        conv.messages.append(msg)
        self.messages[msg.id] = msg
        return msg

    def set_feedback(self, workspace_id: str, message_id: str, rating: str) -> Message:
        msg = self.messages.get(message_id)
        if msg is None or msg.workspace_id != workspace_id:
            raise KeyError("message not found in this workspace")
        msg.feedback = rating
        self.log_audit(workspace_id, "feedback.recorded",
                       {"message_id": message_id, "rating": rating})
        return msg

    def list_conversations(self, workspace_id: str, limit: int = 50) -> list[Conversation]:
        convs = [c for c in self.conversations.values() if c.workspace_id == workspace_id]
        return sorted(convs, key=lambda c: c.created_at, reverse=True)[:limit]

    # -- usage analytics & audit --------------------------------------------
    def record_usage(self, workspace_id: str, event: str, *,
                     api_key_id: str | None = None, latency_ms: float | None = None,
                     detail: str = "") -> None:
        self.usage.append({"workspace_id": workspace_id, "event": event,
                           "api_key_id": api_key_id, "latency_ms": latency_ms,
                           "detail": detail[:200], "ts": time.time()})

    def log_audit(self, workspace_id: str, action: str, detail: dict | None = None,
                  actor: str = "api") -> None:
        self.audit.append({"id": new_id(), "workspace_id": workspace_id,
                           "action": action, "actor": actor,
                           "detail": detail or {}, "ts": time.time()})

    def audit_log(self, workspace_id: str, limit: int = 100) -> list[dict]:
        rows = [a for a in self.audit if a["workspace_id"] == workspace_id]
        return list(reversed(rows[-limit:]))

    def analytics(self, workspace_id: str, documents: int = 0, chunks: int = 0) -> dict:
        events = [e for e in self.usage if e["workspace_id"] == workspace_id]
        chats = [e for e in events if e["event"] == "chat"]
        lat = [e["latency_ms"] for e in chats if e["latency_ms"] is not None]
        msgs = [m for m in self.messages.values()
                if m.workspace_id == workspace_id and m.role == "assistant"]
        up = sum(1 for m in msgs if m.feedback == "up")
        down = sum(1 for m in msgs if m.feedback == "down")
        rated = up + down
        # 7-day daily chat series (oldest → newest), zero-filled.
        today = time.localtime()
        days = []
        for back in range(6, -1, -1):
            day_start = time.mktime((today.tm_year, today.tm_mon, today.tm_mday - back,
                                     0, 0, 0, 0, 0, -1))
            count = sum(1 for e in chats if day_start <= e["ts"] < day_start + 86400)
            days.append({"date": time.strftime("%Y-%m-%d", time.localtime(day_start)),
                         "chats": count})
        top = Counter(e["detail"] for e in chats if e["detail"]).most_common(5)
        return {
            "workspace_id": workspace_id,
            "totals": {
                "chats": len(chats),
                "searches": sum(1 for e in events if e["event"] == "search"),
                "documents_ingested": sum(1 for e in events if e["event"] == "document.ingested"),
                "documents": documents,
                "chunks": chunks,
                "conversations": len(self.list_conversations(workspace_id, limit=10_000)),
                "api_keys_active": sum(1 for k in self.list_api_keys(workspace_id) if not k.revoked),
            },
            "quality": {
                "feedback_up": up, "feedback_down": down,
                "satisfaction_rate": round(up / rated, 3) if rated else None,
            },
            "latency_ms": {
                "avg": round(sum(lat) / len(lat), 1) if lat else None,
                "max": round(max(lat), 1) if lat else None,
                "samples": len(lat),
            },
            "daily_chats_7d": days,
            "top_questions": [{"question": q, "count": n} for q, n in top],
        }
