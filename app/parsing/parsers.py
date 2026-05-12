from __future__ import annotations

import csv
from pathlib import Path

from app.core.models import ParsedSection


class ParserError(RuntimeError):
    pass


class DocumentParser:
    def parse(self, path: str | Path) -> list[ParsedSection]:
        file_path = Path(path)
        suffix = file_path.suffix.lower()
        if suffix in {".md", ".txt"}:
            return self._parse_text(file_path)
        if suffix == ".csv":
            return self._parse_csv(file_path)
        if suffix == ".pdf":
            return self._parse_pdf(file_path)
        if suffix == ".docx":
            return self._parse_docx(file_path)
        raise ParserError(f"Unsupported file type: {suffix}")

    def _parse_text(self, path: Path) -> list[ParsedSection]:
        text = path.read_text(encoding="utf-8")
        if not text.strip():
            raise ParserError("Document has no text")

        sections: list[ParsedSection] = []
        current_title: str | None = None
        current_lines: list[str] = []
        for line in text.splitlines():
            stripped = line.strip()
            if path.suffix.lower() == ".md" and stripped.startswith("#"):
                if current_lines:
                    sections.append(
                        ParsedSection(
                            text="\n".join(current_lines).strip(),
                            section=current_title,
                            metadata={"parser": "markdown"},
                        )
                    )
                    current_lines = []
                current_title = stripped.lstrip("#").strip()
                continue
            current_lines.append(line)

        if current_lines:
            sections.append(
                ParsedSection(
                    text="\n".join(current_lines).strip(),
                    section=current_title,
                    metadata={"parser": "markdown" if path.suffix.lower() == ".md" else "text"},
                )
            )

        return [section for section in sections if section.text.strip()]

    def _parse_csv(self, path: Path) -> list[ParsedSection]:
        rows: list[str] = []
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            for index, row in enumerate(reader, start=1):
                rows.append(f"row {index}: " + " | ".join(cell.strip() for cell in row))
        if not rows:
            raise ParserError("CSV has no rows")
        return [ParsedSection(text="\n".join(rows), section=path.stem, metadata={"parser": "csv"})]

    def _parse_pdf(self, path: Path) -> list[ParsedSection]:
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ParserError("PDF parsing requires pypdf") from exc

        reader = PdfReader(str(path))
        sections: list[ParsedSection] = []
        for page_index, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            if text.strip():
                sections.append(
                    ParsedSection(
                        text=text.strip(),
                        page=page_index,
                        section=f"page {page_index}",
                        metadata={"parser": "pdf"},
                    )
                )
        if not sections:
            raise ParserError("PDF has no extractable text")
        return sections

    def _parse_docx(self, path: Path) -> list[ParsedSection]:
        try:
            from docx import Document
        except ImportError as exc:
            raise ParserError("DOCX parsing requires python-docx") from exc

        document = Document(str(path))
        sections: list[ParsedSection] = []
        current_title: str | None = None
        current_lines: list[str] = []

        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue
            style_name = paragraph.style.name.lower() if paragraph.style else ""
            if "heading" in style_name:
                if current_lines:
                    sections.append(
                        ParsedSection(
                            text="\n".join(current_lines),
                            section=current_title,
                            metadata={"parser": "docx"},
                        )
                    )
                    current_lines = []
                current_title = text
            else:
                current_lines.append(text)

        if current_lines:
            sections.append(
                ParsedSection(
                    text="\n".join(current_lines),
                    section=current_title or path.stem,
                    metadata={"parser": "docx"},
                )
            )
        if not sections:
            raise ParserError("DOCX has no text")
        return sections
