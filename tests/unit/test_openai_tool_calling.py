from __future__ import annotations

from types import SimpleNamespace

from app.core.models import DomainProfile
from app.generation.providers import OpenAILLMProvider
from app.tools.registry import DemoToolRegistry


class FakeResponsesClient:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if len(self.calls) == 1:
            return SimpleNamespace(
                output=[
                    SimpleNamespace(
                        type="function_call",
                        name="get_alarm_history",
                        arguments='{"asset":"P-101","severity":"HIGH"}',
                        call_id="call-1",
                    )
                ],
                output_text="",
            )
        return SimpleNamespace(output=[], output_text="P-101 HIGH 알람 1건이 조회되었습니다. [tool:get_alarm_history]")


class FakeOpenAIClient:
    def __init__(self):
        self.responses = FakeResponsesClient()


class FakeToolRegistry(DemoToolRegistry):
    def __init__(self):
        self.executed = []

    def openai_tool_schemas(self):
        return [
            {
                "type": "function",
                "name": "get_alarm_history",
                "description": "Get alarm history.",
                "parameters": {
                    "type": "object",
                    "properties": {"asset": {"type": "string"}},
                    "additionalProperties": False,
                },
            }
        ]

    def execute_with_output(self, name, arguments):
        self.executed.append((name, arguments))
        trace = SimpleNamespace(
            name=name,
            arguments=arguments,
            status="ok",
            row_count=1,
            result_preview=[{"asset_id": "P-101", "severity": "HIGH"}],
            latency_ms=3,
            error=None,
        )
        return SimpleNamespace(trace=trace, output='{"status":"ok","row_count":1}')


def test_openai_provider_executes_responses_function_call():
    client = FakeOpenAIClient()
    registry = FakeToolRegistry()
    provider = OpenAILLMProvider(api_key="test-key", model_name="gpt-test", client=client)

    answer = provider.generate_with_tools(
        question="P-101 최근 알람 알려줘",
        contexts=[],
        profile=DomainProfile(name="general", description="General"),
        allow_external_context=True,
        tool_registry=registry,
    )

    assert answer.answer_text == "P-101 HIGH 알람 1건이 조회되었습니다. [tool:get_alarm_history]"
    assert answer.confidence_label == "grounded"
    assert answer.tool_calls[0].name == "get_alarm_history"
    assert registry.executed == [("get_alarm_history", {"asset": "P-101", "severity": "HIGH"})]
    assert client.responses.calls[1]["input"][-1]["type"] == "function_call_output"
