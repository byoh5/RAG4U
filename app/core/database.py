from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.models import Citation, DomainProfile, TextChunk, ToolCallTrace


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class Database:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def initialize(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    source_path TEXT NOT NULL UNIQUE,
                    file_name TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    indexed_at TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS chunks (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    page INTEGER,
                    section TEXT,
                    token_count INTEGER NOT NULL,
                    embedding_id TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(document_id) REFERENCES documents(id)
                );

                CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON chunks(document_id);

                CREATE TABLE IF NOT EXISTS queries (
                    id TEXT PRIMARY KEY,
                    question TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    domain_profile TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    latency_ms INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS answers (
                    id TEXT PRIMARY KEY,
                    query_id TEXT NOT NULL,
                    answer_text TEXT NOT NULL,
                    citations_json TEXT NOT NULL,
                    confidence_label TEXT NOT NULL,
                    tool_calls_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(query_id) REFERENCES queries(id)
                );

                CREATE TABLE IF NOT EXISTS profiles (
                    name TEXT PRIMARY KEY,
                    description TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._ensure_column(conn, "answers", "tool_calls_json", "TEXT NOT NULL DEFAULT '[]'")

    @staticmethod
    def _ensure_column(
        conn: sqlite3.Connection, table_name: str, column_name: str, definition: str
    ) -> None:
        columns = {
            str(row["name"])
            for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        }
        if column_name not in columns:
            conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")

    def upsert_document(
        self,
        source_path: str,
        file_name: str,
        file_type: str,
        sha256: str,
        status: str,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        now = utc_now()
        existing = self.get_document_by_path(source_path)
        metadata_json = json.dumps(metadata or {}, ensure_ascii=False)
        with self.connect() as conn:
            if existing:
                conn.execute(
                    """
                    UPDATE documents
                    SET file_name = ?, file_type = ?, hash = ?, status = ?, error = NULL,
                        updated_at = ?, metadata_json = ?
                    WHERE source_path = ?
                    """,
                    (file_name, file_type, sha256, status, now, metadata_json, source_path),
                )
                return str(existing["id"])
            document_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO documents (
                    id, source_path, file_name, file_type, hash, status,
                    created_at, updated_at, metadata_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    source_path,
                    file_name,
                    file_type,
                    sha256,
                    status,
                    now,
                    now,
                    metadata_json,
                ),
            )
            return document_id

    def get_document_by_path(self, source_path: str) -> sqlite3.Row | None:
        with self.connect() as conn:
            return conn.execute(
                "SELECT * FROM documents WHERE source_path = ?", (source_path,)
            ).fetchone()

    def get_document(self, document_id: str) -> sqlite3.Row | None:
        with self.connect() as conn:
            return conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()

    def list_documents(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT d.*, COUNT(c.id) AS chunk_count
                FROM documents d
                LEFT JOIN chunks c ON c.document_id = d.id
                GROUP BY d.id
                ORDER BY d.updated_at DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_document_status(
        self, document_id: str, status: str, error: str | None = None, indexed: bool = False
    ) -> None:
        now = utc_now()
        indexed_at = now if indexed else None
        with self.connect() as conn:
            if indexed:
                conn.execute(
                    """
                    UPDATE documents
                    SET status = ?, error = ?, updated_at = ?, indexed_at = ?
                    WHERE id = ?
                    """,
                    (status, error, now, indexed_at, document_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE documents
                    SET status = ?, error = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (status, error, now, document_id),
                )

    def delete_chunks_for_document(self, document_id: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM chunks WHERE document_id = ?", (document_id,))

    def insert_chunks(self, chunks: Iterable[TextChunk]) -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT INTO chunks (
                    id, document_id, chunk_index, text, page, section, token_count,
                    embedding_id, metadata_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        chunk.id,
                        chunk.document_id,
                        chunk.chunk_index,
                        chunk.text,
                        chunk.page,
                        chunk.section,
                        chunk.token_count,
                        chunk.id,
                        json.dumps(chunk.metadata, ensure_ascii=False),
                        now,
                    )
                    for chunk in chunks
                ],
            )

    def get_chunk(self, chunk_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT c.*, d.file_name, d.source_path, d.file_type
                FROM chunks c
                JOIN documents d ON d.id = c.document_id
                WHERE c.id = ?
                """,
                (chunk_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_chunks(self, document_id: str | None = None) -> list[dict[str, Any]]:
        sql = """
            SELECT c.*, d.file_name, d.source_path, d.file_type
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
        """
        params: tuple[Any, ...] = ()
        if document_id:
            sql += " WHERE c.document_id = ?"
            params = (document_id,)
        sql += " ORDER BY d.file_name, c.chunk_index"
        with self.connect() as conn:
            return [dict(row) for row in conn.execute(sql, params).fetchall()]

    def upsert_profile(self, profile: DomainProfile) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO profiles (name, description, metadata_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    description = excluded.description,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at
                """,
                (
                    profile.name,
                    profile.description,
                    json.dumps(profile.metadata, ensure_ascii=False),
                    utc_now(),
                ),
            )

    def list_profiles(self) -> list[DomainProfile]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM profiles ORDER BY name").fetchall()
        return [
            DomainProfile(
                name=row["name"],
                description=row["description"],
                metadata=json.loads(row["metadata_json"] or "{}"),
            )
            for row in rows
        ]

    def get_profile(self, name: str) -> DomainProfile | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE name = ?", (name,)).fetchone()
        if not row:
            return None
        return DomainProfile(
            name=row["name"],
            description=row["description"],
            metadata=json.loads(row["metadata_json"] or "{}"),
        )

    def save_query_answer(
        self,
        question: str,
        provider: str,
        model: str,
        domain_profile: str,
        latency_ms: int,
        answer_text: str,
        citations: list[Citation],
        confidence_label: str,
        tool_calls: list[ToolCallTrace] | None = None,
    ) -> str:
        query_id = str(uuid.uuid4())
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO queries (
                    id, question, provider, model, domain_profile, created_at, latency_ms
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (query_id, question, provider, model, domain_profile, utc_now(), latency_ms),
            )
            conn.execute(
                """
                INSERT INTO answers (
                    id, query_id, answer_text, citations_json, confidence_label,
                    tool_calls_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    query_id,
                    answer_text,
                    json.dumps([asdict(citation) for citation in citations], ensure_ascii=False),
                    confidence_label,
                    json.dumps(
                        [asdict(tool_call) for tool_call in tool_calls or []],
                        ensure_ascii=False,
                    ),
                    utc_now(),
                ),
            )
        return query_id

    def get_query_answer(self, query_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT q.*, a.answer_text, a.citations_json, a.confidence_label, a.tool_calls_json
                FROM queries q
                JOIN answers a ON a.query_id = q.id
                WHERE q.id = ?
                """,
                (query_id,),
            ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["citations"] = json.loads(result.pop("citations_json") or "[]")
        result["tool_calls"] = json.loads(result.pop("tool_calls_json", "[]") or "[]")
        return result
