from __future__ import annotations

from app.core.models import DomainProfile, RetrievedChunk
from app.generation.providers import CodexLLMProvider


def test_codex_provider_reads_output_last_message_from_cli(tmp_path):
    fake_cli = tmp_path / "fake-codex"
    fake_cli.write_text(
        """#!/usr/bin/env python3
import sys

out = None
for index, arg in enumerate(sys.argv):
    if arg == "-o":
        out = sys.argv[index + 1]
if out:
    open(out, "w", encoding="utf-8").write("근거 기반 답변입니다.")
""",
        encoding="utf-8",
    )
    fake_cli.chmod(0o755)
    provider = CodexLLMProvider(cli_path=str(fake_cli), timeout_seconds=10)
    chunk = RetrievedChunk(
        id="chunk-1",
        document_id="doc-1",
        chunk_index=0,
        text="E37 means blocked airflow.",
        score=0.9,
        page=None,
        section="Error Code E37",
        metadata={"file_name": "manual.md", "source_path": "/tmp/manual.md"},
    )

    answer = provider.generate(
        question="E37은 무엇인가요?",
        contexts=[chunk],
        profile=DomainProfile(name="manual", description="Manual"),
        allow_external_context=True,
    )

    assert answer.answer_text == "근거 기반 답변입니다."
    assert answer.citations[0].file_name == "manual.md"
