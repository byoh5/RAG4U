from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

JsonDict = dict[str, Any]


@dataclass(frozen=True)
class ParsedSection:
    text: str
    page: int | None = None
    section: str | None = None
    metadata: JsonDict = field(default_factory=dict)


@dataclass(frozen=True)
class ScannedFile:
    path: str
    file_name: str
    file_type: str
    sha256: str


@dataclass(frozen=True)
class TextChunk:
    id: str
    document_id: str
    chunk_index: int
    text: str
    page: int | None
    section: str | None
    token_count: int
    metadata: JsonDict = field(default_factory=dict)


@dataclass(frozen=True)
class RetrievedChunk:
    id: str
    document_id: str
    chunk_index: int
    text: str
    score: float
    page: int | None
    section: str | None
    metadata: JsonDict = field(default_factory=dict)


@dataclass(frozen=True)
class Citation:
    chunk_id: str
    file_name: str
    source_path: str
    page: int | None
    section: str | None
    snippet: str
    score: float | None = None


@dataclass(frozen=True)
class ToolCallTrace:
    name: str
    arguments: JsonDict
    status: str
    row_count: int = 0
    result_preview: list[JsonDict] | JsonDict | str | None = None
    latency_ms: int = 0
    error: str | None = None


@dataclass(frozen=True)
class Answer:
    answer_text: str
    citations: list[Citation]
    confidence_label: str
    tool_calls: list[ToolCallTrace] = field(default_factory=list)


@dataclass(frozen=True)
class DomainProfile:
    name: str
    description: str
    metadata: JsonDict = field(default_factory=dict)


@dataclass(frozen=True)
class QueryResult:
    query_id: str
    answer_text: str
    citations: list[Citation]
    confidence_label: str
    retrieved_chunks: list[RetrievedChunk]
    provider: str
    model: str
    latency_ms: int
    tool_calls: list[ToolCallTrace] = field(default_factory=list)
