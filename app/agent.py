"""Agent loop with tool calling.

Tools: search_docs (RAG retrieval) and calculator (safe AST eval).
Without an LLM key, a deterministic planner routes questions to tools and
composes an extractive, cited answer — so demos/tests run offline.
With RAG_OPENAI_API_KEY set, swap `plan()` for a chat-completions
tool-calling call; the tool execution + citation layer stays identical.
"""
import ast
import operator
import re
from dataclasses import dataclass, field

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg}

def safe_calculate(expr: str) -> float:
    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        raise ValueError(f"Unsupported expression: {expr}")
    return float(ev(ast.parse(expr, mode="eval")))

@dataclass
class AgentResult:
    answer: str
    citations: list[dict] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)

_MATH = re.compile(r"(?:what is|calculate|compute)?\s*([0-9][0-9\s\+\-\*/\(\)\.\^]*[0-9\)])\s*\??$", re.I)

class RagAgent:
    def __init__(self, store, embedder) -> None:
        self.store, self.embedder = store, embedder

    async def _search_docs(self, query: str, top_k: int = 4,
                           workspace_id: str = "demo"):
        vec = (await self.embedder.embed([query]))[0]
        return await self.store.search(vec, top_k=top_k, workspace_id=workspace_id)

    async def run(self, question: str, workspace_id: str = "demo",
                  top_k: int = 4) -> AgentResult:
        result = AgentResult(answer="")
        math = _MATH.search(question.strip())
        if math and any(op in math.group(1) for op in "+-*/^"):
            expr = math.group(1).replace("^", "**").strip()
            try:
                value = safe_calculate(expr)
                result.tool_calls.append({"tool": "calculator", "input": expr, "output": value})
                result.answer = f"{expr} = {value:g}"
                return result
            except Exception:
                pass  # fall through to retrieval
        hits = await self._search_docs(question, top_k=top_k,
                                       workspace_id=workspace_id)
        result.tool_calls.append({"tool": "search_docs", "input": question,
                                  "output": f"{len(hits)} chunks"})
        if not hits:
            result.answer = ("I could not find anything relevant in this "
                             "workspace's documents yet. Add a document in the "
                             "admin dashboard (or POST /api/v1/documents) and ask again.")
            return result
        result.citations = [{"doc_id": h.chunk.doc_id, "title": h.chunk.title,
                             "chunk_id": h.chunk.id, "score": round(h.score, 4),
                             "snippet": h.chunk.text[:240]} for h in hits]
        # Extractive synthesis: lead with the best-matching passage, cite sources.
        best = hits[0].chunk
        result.answer = (f"Based on \u201c{best.title}\u201d: {best.text[:600]}"
                         f"\n\nSources: " + ", ".join(
                             f"[{i+1}] {c['title']}" for i, c in enumerate(result.citations)))
        return result
