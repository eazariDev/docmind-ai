"""DocMind AI configuration (env-driven, prefix ``DOCMIND_``; legacy ``RAG_``
variables are still honoured for the LLM/Redis/database settings)."""
import os

from pydantic import ConfigDict
from pydantic_settings import BaseSettings


def _legacy(name: str, default: str = "") -> str:
    return os.getenv(f"DOCMIND_{name}", os.getenv(f"RAG_{name}", default))


class Settings(BaseSettings):
    app_name: str = "DocMind AI"
    tagline: str = "Support & knowledge assistant platform for businesses"
    version: str = "2.0.0"
    env: str = "dev"

    # Demo mode seeds a demo workspace + sample documents. The demo API key
    # is generated per process at startup unless DOCMIND_DEMO_API_KEY is set
    # in the environment — never hardcode a real key here. Demo mode MUST be
    # disabled in production.
    demo_mode: bool = True
    demo_api_key: str = ""
    # Bootstrap key allowed to create workspaces in production. Empty = only
    # the demo admin key (demo mode) can create workspaces.
    bootstrap_api_key: str = ""

    # OpenAI-compatible embeddings/LLM (optional). Empty = local TF-IDF.
    openai_api_key: str = _legacy("OPENAI_API_KEY")
    openai_base_url: str = _legacy("OPENAI_BASE_URL", "https://api.openai.com/v1")
    embedding_model: str = "text-embedding-3-small"
    chat_model: str = "gpt-4o-mini"

    redis_url: str = _legacy("REDIS_URL")          # e.g. redis://localhost:6379/0
    database_url: str = _legacy("DATABASE_URL")  # env only; no default credentials

    rate_limit_per_minute: int = 60                # default per-API-key limit
    chunk_size: int = 800
    chunk_overlap: int = 120

    model_config = ConfigDict(env_prefix="DOCMIND_", env_file=".env", extra="ignore")


settings = Settings()
