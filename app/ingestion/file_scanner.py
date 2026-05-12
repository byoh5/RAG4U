from __future__ import annotations

import hashlib
from pathlib import Path

from app.core.models import ScannedFile

SUPPORTED_EXTENSIONS = {".pdf", ".md", ".txt", ".docx", ".csv"}


def compute_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_path(path: str | Path, recursive: bool = True) -> list[ScannedFile]:
    root = Path(path).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"Path does not exist: {root}")

    if root.is_file():
        candidates = [root]
    else:
        pattern = "**/*" if recursive else "*"
        candidates = [candidate for candidate in root.glob(pattern) if candidate.is_file()]

    scanned: list[ScannedFile] = []
    for candidate in sorted(candidates):
        suffix = candidate.suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            continue
        scanned.append(
            ScannedFile(
                path=str(candidate),
                file_name=candidate.name,
                file_type=suffix.lstrip("."),
                sha256=compute_sha256(candidate),
            )
        )
    return scanned
