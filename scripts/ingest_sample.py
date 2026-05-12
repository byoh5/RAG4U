from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.services import create_services


def main() -> None:
    services = create_services()
    manual = services.indexer.register_path(
        "data/samples/manual",
        domain_profile="manual",
        recursive=True,
        force=False,
    )
    policy = services.indexer.register_path(
        "data/samples/policy",
        domain_profile="internal-policy",
        recursive=True,
        force=False,
    )
    documents = [*manual.documents, *policy.documents]
    print(
        "indexed="
        f"{manual.indexed + policy.indexed} "
        f"skipped={manual.skipped + policy.skipped} "
        f"failed={manual.failed + policy.failed}"
    )
    for document in documents:
        print(
            f"{document.status}: {document.file_name} chunks={document.chunk_count}"
            + (f" error={document.error}" if document.error else "")
        )


if __name__ == "__main__":
    main()
