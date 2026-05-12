from __future__ import annotations

import pytest

from app.chunking.chunker import TextChunker
from app.core.database import Database
from app.embeddings.providers import HashingEmbeddingProvider
from app.generation.providers import ExternalContextNotAllowed, OpenAILLMProvider
from app.generation.service import QueryService
from app.ingestion.indexer import IndexingService
from app.parsing.parsers import DocumentParser
from app.profiles.manager import ProfileManager
from app.retrieval.retriever import RetrievalService
from app.retrieval.vector_store import InMemoryVectorStore


def build_services(tmp_path):
    db = Database(str(tmp_path / "app.sqlite"))
    profiles = ProfileManager(db)
    embeddings = HashingEmbeddingProvider()
    vector_store = InMemoryVectorStore()
    indexer = IndexingService(
        db=db,
        parser=DocumentParser(),
        chunker=TextChunker(chunk_size=40, chunk_overlap=5),
        embedding_provider=embeddings,
        vector_store=vector_store,
    )
    retriever = RetrievalService(
        db=db,
        embedding_provider=embeddings,
        vector_store=vector_store,
        relevance_threshold=-1.0,
    )
    return db, profiles, indexer, retriever


def test_indexing_skips_unchanged_document_and_retrieves_metadata(tmp_path):
    sample = tmp_path / "manual.md"
    sample.write_text("# Error E37\n\nE37 means blocked airflow and clogged filter.", encoding="utf-8")
    db, _profiles, indexer, retriever = build_services(tmp_path)

    first = indexer.register_path(str(tmp_path), domain_profile="manual")
    second = indexer.register_path(str(tmp_path), domain_profile="manual")
    results = retriever.retrieve("E37 blocked airflow", top_k=1)

    assert first.indexed == 1
    assert second.skipped == 1
    assert len(db.list_documents()) == 1
    assert results[0].metadata["file_name"] == "manual.md"
    assert "blocked airflow" in results[0].text


def test_query_service_rejects_external_provider_without_consent(tmp_path):
    sample = tmp_path / "manual.md"
    sample.write_text("# Error E37\n\nE37 means blocked airflow and clogged filter.", encoding="utf-8")
    db, profiles, indexer, retriever = build_services(tmp_path)
    indexer.register_path(str(tmp_path), domain_profile="manual")
    query_service = QueryService(
        db=db,
        retriever=retriever,
        profiles=profiles,
        llm_provider=OpenAILLMProvider(api_key="", model_name=""),
    )

    with pytest.raises(ExternalContextNotAllowed):
        query_service.ask("E37 blocked airflow", domain_profile="manual", allow_external_context=False)


def test_query_service_rejects_tools_for_non_openai_provider(tmp_path):
    sample = tmp_path / "manual.md"
    sample.write_text("# Pump P-101\n\nPump P-101 has pressure alarms.", encoding="utf-8")
    db, profiles, indexer, retriever = build_services(tmp_path)
    indexer.register_path(str(tmp_path), domain_profile="manual")
    from app.generation.providers import MockGroundedLLMProvider

    query_service = QueryService(
        db=db,
        retriever=retriever,
        profiles=profiles,
        llm_provider=MockGroundedLLMProvider(),
    )

    with pytest.raises(ValueError, match="Agent DB tools"):
        query_service.ask(
            "P-101 최근 알람 알려줘",
            domain_profile="manual",
            allow_external_context=False,
            enable_tools=True,
        )
