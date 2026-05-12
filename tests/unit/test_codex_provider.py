from __future__ import annotations

from app.core.models import DomainProfile, RetrievedChunk
from app.generation.providers import CodexLLMProvider
from app.tools.postgres import ToolQueryParams
from app.tools.registry import DemoToolRegistry


class FakeToolDatabase:
    def get_alarm_history(self, params: ToolQueryParams):
        return [{"asset_id": params.asset, "severity": "HIGH", "message": "Pressure high"}]

    def get_sensor_trend(self, params: ToolQueryParams):
        return []

    def get_maintenance_history(self, params: ToolQueryParams):
        return []

    def status(self):
        return {"connected": True, "tables": {"alarm_events": 1}}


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


def test_codex_provider_can_select_and_execute_db_tools(tmp_path):
    fake_cli = tmp_path / "fake-codex"
    fake_cli.write_text(
        """#!/usr/bin/env python3
import sys

out = None
for index, arg in enumerate(sys.argv):
    if arg == "-o":
        out = sys.argv[index + 1]
prompt = sys.argv[-1]
if "Select DB tools needed" in prompt:
    text = '{"tool_calls":[{"name":"get_alarm_history","arguments":{"asset":"P-101","severity":"HIGH"}}]}'
else:
    text = "get_alarm_history 도구로 P-101 HIGH 알람 1건을 확인했습니다."
if out:
    open(out, "w", encoding="utf-8").write(text)
""",
        encoding="utf-8",
    )
    fake_cli.chmod(0o755)
    provider = CodexLLMProvider(cli_path=str(fake_cli), timeout_seconds=10)
    registry = DemoToolRegistry(db=FakeToolDatabase())

    answer = provider.generate_with_tools(
        question="P-101 최근 알람 알려줘",
        contexts=[],
        profile=DomainProfile(name="general", description="General"),
        allow_external_context=True,
        tool_registry=registry,
    )

    assert answer.answer_text == "get_alarm_history 도구로 P-101 HIGH 알람 1건을 확인했습니다."
    assert answer.tool_calls[0].name == "get_alarm_history"
    assert answer.tool_calls[0].row_count == 1
    assert answer.tool_calls[0].result_preview[0]["asset_id"] == "P-101"
