from __future__ import annotations

from app.core.database import Database
from app.core.models import RetrievedChunk
from app.embeddings.providers import EmbeddingProvider
from app.retrieval.vector_store import VectorStore


class RetrievalService:
    def __init__(
        self,
        db: Database,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
        relevance_threshold: float = 0.2,
    ):
        self.db = db
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self.relevance_threshold = relevance_threshold

    def retrieve(self, question: str, top_k: int = 5) -> list[RetrievedChunk]:
        embedding = self.embedding_provider.embed_query(question)
        raw_results = self.vector_store.query(embedding, top_k=top_k * 2)
        deduped: list[RetrievedChunk] = []
        seen_documents: set[str] = set()
        seen_chunks: set[str] = set()

        for result in raw_results:
            if result.id in seen_chunks:
                continue
            enriched = self._enrich(result)
            if enriched.score < self.relevance_threshold:
                continue
            seen_chunks.add(enriched.id)
            deduped.append(enriched)
            seen_documents.add(enriched.document_id)
            if len(deduped) >= top_k:
                break

        if len(deduped) < top_k:
            for result in raw_results:
                if result.id in seen_chunks or result.document_id in seen_documents:
                    continue
                enriched = self._enrich(result)
                if enriched.score < self.relevance_threshold:
                    continue
                seen_chunks.add(enriched.id)
                deduped.append(enriched)
                if len(deduped) >= top_k:
                    break
        return deduped

    def _enrich(self, result: RetrievedChunk) -> RetrievedChunk:
        stored = self.db.get_chunk(result.id)
        if not stored:
            return result
        metadata = {**result.metadata}
        metadata.update(
            {
                "file_name": stored["file_name"],
                "source_path": stored["source_path"],
                "file_type": stored["file_type"],
            }
        )
        return RetrievedChunk(
            id=result.id,
            document_id=result.document_id,
            chunk_index=result.chunk_index,
            text=stored["text"],
            score=result.score,
            page=stored["page"],
            section=stored["section"],
            metadata=metadata,
        )
