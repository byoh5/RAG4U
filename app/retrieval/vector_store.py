from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Protocol

from app.core.models import RetrievedChunk, TextChunk


class VectorStore(Protocol):
    def upsert(self, chunks: Sequence[TextChunk], embeddings: Sequence[Sequence[float]]) -> None:
        ...

    def delete_document(self, document_id: str) -> None:
        ...

    def query(self, embedding: Sequence[float], top_k: int) -> list[RetrievedChunk]:
        ...


def _clean_metadata(metadata: dict) -> dict:
    cleaned = {}
    for key, value in metadata.items():
        if value is None:
            cleaned[key] = ""
        elif isinstance(value, (str, int, float, bool)):
            cleaned[key] = value
        else:
            cleaned[key] = str(value)
    return cleaned


class ChromaVectorStore:
    def __init__(self, path: str, collection_name: str = "rag_chunks"):
        try:
            import chromadb
        except ImportError as exc:
            raise RuntimeError("Chroma requires chromadb. Run `pip install -r requirements.txt`.") from exc
        self.client = chromadb.PersistentClient(path=path)
        self.collection = self.client.get_or_create_collection(name=collection_name)

    def upsert(self, chunks: Sequence[TextChunk], embeddings: Sequence[Sequence[float]]) -> None:
        if not chunks:
            return
        self.collection.upsert(
            ids=[chunk.id for chunk in chunks],
            embeddings=[list(embedding) for embedding in embeddings],
            documents=[chunk.text for chunk in chunks],
            metadatas=[_clean_metadata(chunk.metadata) for chunk in chunks],
        )

    def delete_document(self, document_id: str) -> None:
        self.collection.delete(where={"document_id": document_id})

    def query(self, embedding: Sequence[float], top_k: int) -> list[RetrievedChunk]:
        raw = self.collection.query(query_embeddings=[list(embedding)], n_results=top_k)
        ids = raw.get("ids", [[]])[0]
        documents = raw.get("documents", [[]])[0]
        metadatas = raw.get("metadatas", [[]])[0]
        distances = raw.get("distances", [[]])[0]
        results: list[RetrievedChunk] = []
        for chunk_id, text, metadata, distance in zip(ids, documents, metadatas, distances, strict=False):
            score = 1.0 / (1.0 + float(distance))
            results.append(
                RetrievedChunk(
                    id=chunk_id,
                    document_id=str(metadata.get("document_id", "")),
                    chunk_index=int(metadata.get("chunk_index", 0) or 0),
                    text=text,
                    score=score,
                    page=int(metadata["page"]) if str(metadata.get("page", "")).isdigit() else None,
                    section=str(metadata.get("section") or "") or None,
                    metadata=dict(metadata),
                )
            )
        return results


class InMemoryVectorStore:
    def __init__(self):
        self._vectors: dict[str, list[float]] = {}
        self._chunks: dict[str, TextChunk] = {}

    def upsert(self, chunks: Sequence[TextChunk], embeddings: Sequence[Sequence[float]]) -> None:
        for chunk, embedding in zip(chunks, embeddings, strict=True):
            self._chunks[chunk.id] = chunk
            self._vectors[chunk.id] = list(embedding)

    def delete_document(self, document_id: str) -> None:
        ids = [
            chunk_id
            for chunk_id, chunk in self._chunks.items()
            if chunk.document_id == document_id
        ]
        for chunk_id in ids:
            self._chunks.pop(chunk_id, None)
            self._vectors.pop(chunk_id, None)

    def query(self, embedding: Sequence[float], top_k: int) -> list[RetrievedChunk]:
        scored: list[tuple[float, TextChunk]] = []
        for chunk_id, vector in self._vectors.items():
            scored.append((cosine_similarity(embedding, vector), self._chunks[chunk_id]))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            RetrievedChunk(
                id=chunk.id,
                document_id=chunk.document_id,
                chunk_index=chunk.chunk_index,
                text=chunk.text,
                score=score,
                page=chunk.page,
                section=chunk.section,
                metadata=chunk.metadata,
            )
            for score, chunk in scored[:top_k]
        ]


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    numerator = sum(a * b for a, b in zip(left, right, strict=False))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)
