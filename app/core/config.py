from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: str | Path = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    database_path: str = "data/app.sqlite"
    chroma_path: str = "data/indexes/chroma"
    evaluation_path: str = "data/evaluation/evaluation_cases.jsonl"
    embedding_provider: str = "sentence-transformers"
    embedding_model: str = "intfloat/multilingual-e5-small"
    chunk_size: int = 800
    chunk_overlap: int = 120
    top_k: int = 5
    relevance_threshold: float = 0.2
    openai_api_key: str = ""
    openai_model: str = ""
    codex_cli_path: str = "/Applications/Codex.app/Contents/Resources/codex"
    codex_model: str = ""
    codex_timeout_seconds: int = 120
    api_base_url: str = "http://localhost:8000"
    vector_collection: str = "rag_chunks"
    vector_backend: str = "chroma"
    use_hash_embeddings_for_tests: bool = False
    enable_agent_tools: bool = True
    tool_db_url: str = "postgresql://rag4u:rag4u@localhost:5433/rag4u_tools"

    @classmethod
    def from_env(cls) -> Settings:
        load_dotenv()
        return cls(
            database_path=os.getenv("APP_DATABASE_PATH", cls.database_path),
            chroma_path=os.getenv("APP_CHROMA_PATH", cls.chroma_path),
            evaluation_path=os.getenv("APP_EVALUATION_PATH", cls.evaluation_path),
            embedding_provider=os.getenv("APP_EMBEDDING_PROVIDER", cls.embedding_provider),
            embedding_model=os.getenv("APP_EMBEDDING_MODEL", cls.embedding_model),
            chunk_size=int(os.getenv("APP_CHUNK_SIZE", str(cls.chunk_size))),
            chunk_overlap=int(os.getenv("APP_CHUNK_OVERLAP", str(cls.chunk_overlap))),
            top_k=int(os.getenv("APP_TOP_K", str(cls.top_k))),
            relevance_threshold=float(
                os.getenv("APP_RELEVANCE_THRESHOLD", str(cls.relevance_threshold))
            ),
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            openai_model=os.getenv("OPENAI_MODEL", ""),
            codex_cli_path=os.getenv("CODEX_CLI_PATH", cls.codex_cli_path),
            codex_model=os.getenv("CODEX_MODEL", ""),
            codex_timeout_seconds=int(
                os.getenv("CODEX_TIMEOUT_SECONDS", str(cls.codex_timeout_seconds))
            ),
            api_base_url=os.getenv("APP_API_BASE_URL", cls.api_base_url),
            vector_collection=os.getenv("APP_VECTOR_COLLECTION", cls.vector_collection),
            vector_backend=os.getenv("APP_VECTOR_BACKEND", cls.vector_backend),
            use_hash_embeddings_for_tests=_bool_env("APP_USE_HASH_EMBEDDINGS", False),
            enable_agent_tools=_bool_env("APP_ENABLE_AGENT_TOOLS", cls.enable_agent_tools),
            tool_db_url=os.getenv("APP_TOOL_DB_URL", cls.tool_db_url),
        )

    def ensure_runtime_dirs(self) -> None:
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        Path(self.chroma_path).mkdir(parents=True, exist_ok=True)
        Path(self.evaluation_path).parent.mkdir(parents=True, exist_ok=True)
