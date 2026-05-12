from __future__ import annotations

from app.ingestion.file_scanner import compute_sha256, scan_path


def test_scan_path_filters_supported_files(tmp_path):
    markdown = tmp_path / "manual.md"
    markdown.write_text("# Manual\n\nError E37 means blocked airflow.", encoding="utf-8")
    ignored = tmp_path / "image.png"
    ignored.write_bytes(b"not indexed")

    scanned = scan_path(tmp_path)

    assert [item.file_name for item in scanned] == ["manual.md"]
    assert scanned[0].sha256 == compute_sha256(markdown)
