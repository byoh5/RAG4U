from __future__ import annotations

from dataclasses import dataclass

from app.chunking.chunker import TextChunker
from app.core.config import Settings
from app.core.database import Database
from app.embeddings.providers import create_embedding_provider
from app.generation.providers import create_llm_provider
from app.generation.service import QueryService
from app.ingestion.indexer import IndexingService
from app.parsing.parsers import DocumentParser
from app.profiles.manager import ProfileManager
from app.retrieval.retriever import RetrievalService
from app.retrieval.vector_store import ChromaVectorStore, InMemoryVectorStore
from app.tools.postgres import PostgresToolDatabase
from app.tools.registry import DemoToolRegistry


@dataclass
class AppServices:
    settings: Settings
    db: Database
    profiles: ProfileManager
    indexer: IndexingService
    retriever: RetrievalService
    tool_registry: DemoToolRegistry

    def query_service(self, provider: str = "openai") -> QueryService:
        llm = create_llm_provider(
            provider=provider,
            api_key=self.settings.openai_api_key,
            model_name=self.settings.openai_model,
            codex_cli_path=self.settings.codex_cli_path,
            codex_model=self.settings.codex_model,
            codex_timeout_seconds=self.settings.codex_timeout_seconds,
        )
        return QueryService(self.db, self.retriever, self.profiles, llm, self.tool_registry)


def create_services(settings: Settings | None = None) -> AppServices:
    settings = settings or Settings.from_env()
    settings.ensure_runtime_dirs()
    db = Database(settings.database_path)
    profiles = ProfileManager(db)
    embedding_provider = create_embedding_provider(
        settings.embedding_provider,
        settings.embedding_model,
    )
    vector_store = (
        InMemoryVectorStore()
        if settings.vector_backend.lower() == "memory"
        else ChromaVectorStore(settings.chroma_path, settings.vector_collection)
    )
    chunker = TextChunker(settings.chunk_size, settings.chunk_overlap)
    parser = DocumentParser()
    indexer = IndexingService(db, parser, chunker, embedding_provider, vector_store)
    retriever = RetrievalService(
        db,
        embedding_provider,
        vector_store,
        relevance_threshold=settings.relevance_threshold,
    )
    tool_registry = DemoToolRegistry(
        db=PostgresToolDatabase(settings.tool_db_url),
        enabled=settings.enable_agent_tools,
    )
    return AppServices(
        settings=settings,
        db=db,
        profiles=profiles,
        indexer=indexer,
        retriever=retriever,
        tool_registry=tool_registry,
    )
