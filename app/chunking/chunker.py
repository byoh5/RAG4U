from __future__ import annotations

from collections.abc import Iterable

from app.core.models import ParsedSection, TextChunk


def approximate_token_count(text: str) -> int:
    return len(text.split())


class TextChunker:
    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 120):
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        if chunk_overlap < 0:
            raise ValueError("chunk_overlap cannot be negative")
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk(
        self,
        document_id: str,
        sections: Iterable[ParsedSection],
        base_metadata: dict,
    ) -> list[TextChunk]:
        chunks: list[TextChunk] = []
        for section in sections:
            section_text = " ".join(section.text.split())
            if not section_text:
                continue
            words = section_text.split()
            if len(words) <= self.chunk_size:
                chunks.append(
                    self._build_chunk(document_id, len(chunks), words, section, base_metadata)
                )
                continue

            step = self.chunk_size - self.chunk_overlap
            start = 0
            while start < len(words):
                window = words[start : start + self.chunk_size]
                chunks.append(
                    self._build_chunk(document_id, len(chunks), window, section, base_metadata)
                )
                if start + self.chunk_size >= len(words):
                    break
                start += step
        return chunks

    def _build_chunk(
        self,
        document_id: str,
        chunk_index: int,
        words: list[str],
        section: ParsedSection,
        base_metadata: dict,
    ) -> TextChunk:
        text = " ".join(words).strip()
        metadata = {
            **base_metadata,
            **section.metadata,
            "document_id": document_id,
            "chunk_index": chunk_index,
            "page": section.page,
            "section": section.section,
        }
        return TextChunk(
            id=f"{document_id}:{chunk_index}",
            document_id=document_id,
            chunk_index=chunk_index,
            text=text,
            page=section.page,
            section=section.section,
            token_count=approximate_token_count(text),
            metadata=metadata,
        )
