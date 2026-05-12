from __future__ import annotations

from app.chunking.chunker import TextChunker
from app.core.models import ParsedSection
from app.parsing.parsers import DocumentParser


def test_markdown_parser_preserves_heading_sections(tmp_path):
    path = tmp_path / "manual.md"
    path.write_text("# Error Code E37\n\nClean the intake filter.\n\n# Safety\n\nDisconnect power.", encoding="utf-8")

    sections = DocumentParser().parse(path)

    assert [section.section for section in sections] == ["Error Code E37", "Safety"]
    assert sections[0].text == "Clean the intake filter."


def test_chunker_overlaps_long_sections():
    words = [f"word{i}" for i in range(12)]
    path_metadata = {"file_name": "sample.md", "source_path": "/tmp/sample.md", "domain": "manual"}
    sections = [ParsedSection(text=" ".join(words), section="Long Section")]
    chunker = TextChunker(chunk_size=5, chunk_overlap=2)

    chunks = chunker.chunk("doc-1", sections, path_metadata)

    assert len(chunks) == 4
    assert chunks[0].text == "word0 word1 word2 word3 word4"
    assert chunks[1].text.startswith("word3 word4")
    assert chunks[0].metadata["file_name"] == "sample.md"
