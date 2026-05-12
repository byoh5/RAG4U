from __future__ import annotations

import json
from dataclasses import dataclass

from app.chunking.chunker import TextChunker
from app.core.database import Database
from app.embeddings.providers import EmbeddingProvider
from app.ingestion.file_scanner import scan_path
from app.parsing.parsers import DocumentParser
from app.retrieval.vector_store import VectorStore


@dataclass(frozen=True)
class IndexedDocumentResult:
    document_id: str
    file_name: str
    status: str
    chunk_count: int
    error: str | None = None


@dataclass(frozen=True)
class IndexingSummary:
    indexed: int
    skipped: int
    failed: int
    documents: list[IndexedDocumentResult]


class IndexingService:
    def __init__(
        self,
        db: Database,
        parser: DocumentParser,
        chunker: TextChunker,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
    ):
        self.db = db
        self.parser = parser
        self.chunker = chunker
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store

    def register_path(
        self,
        path: str,
        domain_profile: str = "general",
        recursive: bool = True,
        force: bool = False,
    ) -> IndexingSummary:
        scanned_files = scan_path(path, recursive=recursive)
        results: list[IndexedDocumentResult] = []
        indexed = skipped = failed = 0

        for scanned in scanned_files:
            existing = self.db.get_document_by_path(scanned.path)
            if (
                existing
                and existing["hash"] == scanned.sha256
                and existing["status"] == "indexed"
                and not force
            ):
                skipped += 1
                results.append(
                    IndexedDocumentResult(
                        document_id=str(existing["id"]),
                        file_name=scanned.file_name,
                        status="skipped",
                        chunk_count=len(self.db.list_chunks(str(existing["id"]))),
                    )
                )
                continue

            document_id = self.db.upsert_document(
                source_path=scanned.path,
                file_name=scanned.file_name,
                file_type=scanned.file_type,
                sha256=scanned.sha256,
                status="indexing",
                metadata={"domain": domain_profile},
            )
            try:
                self.vector_store.delete_document(document_id)
                self.db.delete_chunks_for_document(document_id)
                sections = self.parser.parse(scanned.path)
                base_metadata = {
                    "document_id": document_id,
                    "source_path": scanned.path,
                    "file_name": scanned.file_name,
                    "file_type": scanned.file_type,
                    "domain": domain_profile,
                    "hash": scanned.sha256,
                }
                chunks = self.chunker.chunk(document_id, sections, base_metadata)
                if not chunks:
                    raise ValueError("No chunks created from document")
                embeddings = self.embedding_provider.embed([chunk.text for chunk in chunks])
                self.vector_store.upsert(chunks, embeddings)
                self.db.insert_chunks(chunks)
                self.db.mark_document_status(document_id, "indexed", indexed=True)
                indexed += 1
                results.append(
                    IndexedDocumentResult(
                        document_id=document_id,
                        file_name=scanned.file_name,
                        status="indexed",
                        chunk_count=len(chunks),
                    )
                )
            except Exception as exc:  # noqa: BLE001 - persist parser/provider errors per document.
                failed += 1
                message = str(exc)
                self.db.mark_document_status(document_id, "failed", error=message)
                results.append(
                    IndexedDocumentResult(
                        document_id=document_id,
                        file_name=scanned.file_name,
                        status="failed",
                        chunk_count=0,
                        error=message,
                    )
                )

        return IndexingSummary(indexed=indexed, skipped=skipped, failed=failed, documents=results)

    def reindex(self, document_ids: list[str] | None = None, force: bool = False) -> IndexingSummary:
        documents = self.db.list_documents()
        if document_ids:
            allowed = set(document_ids)
            documents = [document for document in documents if document["id"] in allowed]

        indexed = skipped = failed = 0
        results: list[IndexedDocumentResult] = []
        for document in documents:
            summary = self.register_path(
                document["source_path"],
                domain_profile=self._document_domain(document),
                recursive=False,
                force=force,
            )
            indexed += summary.indexed
            skipped += summary.skipped
            failed += summary.failed
            results.extend(summary.documents)
        return IndexingSummary(indexed=indexed, skipped=skipped, failed=failed, documents=results)

    def _document_domain(self, document: dict) -> str:
        try:
            metadata = json.loads(document.get("metadata_json") or "{}")
        except json.JSONDecodeError:
            return "general"
        return str(metadata.get("domain") or "general")
