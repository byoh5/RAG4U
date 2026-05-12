from __future__ import annotations

import json
import subprocess
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any, Protocol

from app.core.models import Answer, Citation, DomainProfile, RetrievedChunk
from app.tools.registry import DemoToolRegistry


class ExternalContextNotAllowed(PermissionError):
    pass


class LLMProvider(Protocol):
    provider_name: str
    model_name: str
    requires_external_context: bool
    supports_tools: bool

    def generate(
        self,
        question: str,
        contexts: list[RetrievedChunk],
        profile: DomainProfile,
        allow_external_context: bool,
    ) -> Answer:
        ...

    def generate_with_tools(
        self,
        question: str,
        contexts: list[RetrievedChunk],
        profile: DomainProfile,
        allow_external_context: bool,
        tool_registry: DemoToolRegistry,
    ) -> Answer:
        ...


def citation_from_chunk(chunk: RetrievedChunk) -> Citation:
    snippet = chunk.text[:500]
    return Citation(
        chunk_id=chunk.id,
        file_name=str(chunk.metadata.get("file_name", "")),
        source_path=str(chunk.metadata.get("source_path", "")),
        page=chunk.page,
        section=chunk.section,
        snippet=snippet,
        score=chunk.score,
    )


class MockGroundedLLMProvider:
    provider_name = "mock"
    model_name = "mock-grounded"
    requires_external_context = False
    supports_tools = False

    def generate(
        self,
        question: str,
        contexts: list[RetrievedChunk],
        profile: DomainProfile,
        allow_external_context: bool,
    ) -> Answer:
        del question, profile, allow_external_context
        citations = [citation_from_chunk(chunk) for chunk in contexts[:3]]
        if not citations:
            return Answer(
                answer_text="문서에서 근거를 찾지 못함.",
                citations=[],
                confidence_label="no_evidence",
            )
        answer = "검색된 문서 근거에 따르면 다음 내용이 관련됩니다: " + contexts[0].text[:300]
        return Answer(answer_text=answer, citations=citations, confidence_label="grounded")

    def generate_with_tools(
        self,
        question: str,
        contexts: list[RetrievedChunk],
        profile: DomainProfile,
        allow_external_context: bool,
        tool_registry: DemoToolRegistry,
    ) -> Answer:
        del question, contexts, profile, allow_external_context, tool_registry
        raise ValueError("Agent DB tools are supported only by the openai or codex provider.")


class OpenAILLMProvider:
    provider_name = "openai"
    requires_external_context = True
    supports_tools = True

    def __init__(self, api_key: str, model_name: str, client: Any | None = None):
        self.api_key = api_key
        self.model_name = model_name
        self.client = client

    def generate(
        self,
        question: str,
        contexts: list[RetrievedChunk],
        profile: DomainProfile,
        allow_external_context: bool,
    ) -> Answer:
        if not allow_external_context:
            raise ExternalContextNotAllowed(
                "OpenAI provider requires allow_external_context=true because retrieved chunks "
                "will be sent to an external LLM."
            )
        if not self.api_key or not self.model_name:
            raise RuntimeError("OPENAI_API_KEY and OPENAI_MODEL must be set in .env")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("OpenAI provider requires the openai package") from exc

        client = OpenAI(api_key=self.api_key)
        prompt = build_grounded_prompt(question, contexts, profile)
        response = client.chat.completions.create(
            model=self.model_name,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You answer only from provided evidence. If evidence is insufficient, "
                        "say '문서에서 근거를 찾지 못함.' Include concise Korean answers."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.0,
        )
        answer_text = response.choices[0].message.content or ""
        citations = [citation_from_chunk(chunk) for chunk in contexts[:3]]
        if not answer_text.strip() or not citations:
            return Answer(
                answer_text="문서에서 근거를 찾지 못함.",
                citations=[],
                confidence_label="no_evidence",
            )
        return Answer(
            answer_text=answer_text.strip(),
            citations=citations,
            confidence_label="grounded",
        )

    def generate_with_tools(
        self,
        question: str,
        contexts: list[RetrievedChunk],
        profile: DomainProfile,
        allow_external_context: bool,
        tool_registry: DemoToolRegistry,
    ) -> Answer:
        if not allow_external_context:
            raise ExternalContextNotAllowed(
                "OpenAI provider requires allow_external_context=true because retrieved chunks "
                "and tool results will be sent to an external LLM."
            )
        if not self.api_key or not self.model_name:
            raise RuntimeError("OPENAI_API_KEY and OPENAI_MODEL must be set in .env")

        client = self._client()
        citations = [citation_from_chunk(chunk) for chunk in contexts[:3]]
        input_items: list[Any] = [
            {
                "role": "user",
                "content": build_agentic_prompt(question, contexts, profile),
            }
        ]
        tools = tool_registry.openai_tool_schemas()
        tool_calls = []
        response = client.responses.create(
            model=self.model_name,
            instructions=(
                "You are a Korean industrial operations assistant. Use provided RAG evidence "
                "and call the available database tools when alarm history, sensor trend, or "
                "maintenance history is needed. Do not invent database facts."
            ),
            input=input_items,
            tools=tools,
            store=False,
        )

        for _step in range(3):
            function_calls = _function_calls(response)
            if not function_calls:
                break
            input_items += list(getattr(response, "output", []) or [])
            for call in function_calls:
                arguments = _parse_tool_arguments(call["arguments"])
                result = tool_registry.execute_with_output(call["name"], arguments)
                tool_calls.append(result.trace)
                input_items.append(
                    {
                        "type": "function_call_output",
                        "call_id": call["call_id"],
                        "output": result.output,
                    }
                )
            response = client.responses.create(
                model=self.model_name,
                instructions=(
                    "Answer in Korean from RAG evidence and tool outputs only. Include cited "
                    "document markers when using document evidence and mention tool names when "
                    "using database results."
                ),
                input=input_items,
                tools=tools,
                store=False,
            )

        answer_text = _response_output_text(response).strip()
        if not answer_text and not tool_calls and not citations:
            return Answer(
                answer_text="문서와 DB 도구에서 근거를 찾지 못함.",
                citations=[],
                confidence_label="no_evidence",
                tool_calls=[],
            )
        if not answer_text:
            answer_text = _fallback_tool_answer(tool_calls)
        confidence = "grounded" if (tool_calls or citations) else "no_evidence"
        return Answer(
            answer_text=answer_text,
            citations=citations,
            confidence_label=confidence,
            tool_calls=tool_calls,
        )

    def _client(self):
        if self.client is not None:
            return self.client
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("OpenAI provider requires the openai package") from exc
        self.client = OpenAI(api_key=self.api_key)
        return self.client


class CodexLLMProvider:
    provider_name = "codex"
    requires_external_context = True
    supports_tools = True

    def __init__(
        self,
        cli_path: str = "/Applications/Codex.app/Contents/Resources/codex",
        model_name: str = "",
        timeout_seconds: int = 120,
    ):
        self.cli_path = cli_path
        self.model_name = model_name or "codex-chatgpt-oauth"
        self.timeout_seconds = timeout_seconds

    def generate(
        self,
        question: str,
        contexts: list[RetrievedChunk],
        profile: DomainProfile,
        allow_external_context: bool,
    ) -> Answer:
        if not allow_external_context:
            raise ExternalContextNotAllowed(
                "Codex provider requires allow_external_context=true because retrieved chunks "
                "will be sent to your ChatGPT/Codex session."
            )
        if not Path(self.cli_path).exists():
            raise RuntimeError(
                f"Codex CLI not found at {self.cli_path}. Set CODEX_CLI_PATH or install Codex."
            )

        prompt = build_grounded_prompt(question, contexts, profile)
        prompt += (
            "\n\nReturn only the final answer in Korean. Do not edit files, run commands, "
            "or inspect the repository. Use the evidence above and include uncertainty when needed."
        )
        answer_text = self._run_codex(prompt)

        citations = [citation_from_chunk(chunk) for chunk in contexts[:3]]
        if not answer_text or not citations:
            return Answer(
                answer_text="문서에서 근거를 찾지 못함.",
                citations=[],
                confidence_label="no_evidence",
            )
        return Answer(
            answer_text=answer_text,
            citations=citations,
            confidence_label="grounded",
        )

    def generate_with_tools(
        self,
        question: str,
        contexts: list[RetrievedChunk],
        profile: DomainProfile,
        allow_external_context: bool,
        tool_registry: DemoToolRegistry,
    ) -> Answer:
        if not allow_external_context:
            raise ExternalContextNotAllowed(
                "Codex provider requires allow_external_context=true because retrieved chunks "
                "and DB tool results will be sent to your ChatGPT/Codex session."
            )
        if not Path(self.cli_path).exists():
            raise RuntimeError(
                f"Codex CLI not found at {self.cli_path}. Set CODEX_CLI_PATH or install Codex."
            )

        citations = [citation_from_chunk(chunk) for chunk in contexts[:3]]
        selection_prompt = build_codex_tool_selection_prompt(
            question=question,
            contexts=contexts,
            profile=profile,
            tool_registry=tool_registry,
        )
        selection_text = self._run_codex(selection_prompt)
        selected_calls = _parse_codex_tool_selection(selection_text)
        tool_calls = []
        tool_outputs = []
        for selected_call in selected_calls[:3]:
            result = tool_registry.execute_with_output(
                str(selected_call.get("name", "")),
                selected_call.get("arguments") or {},
            )
            tool_calls.append(result.trace)
            tool_outputs.append(result.output)

        answer_prompt = build_codex_tool_answer_prompt(
            question=question,
            contexts=contexts,
            profile=profile,
            tool_calls=tool_calls,
            tool_outputs=tool_outputs,
        )
        answer_text = self._run_codex(answer_prompt)
        if not answer_text and not tool_calls and not citations:
            return Answer(
                answer_text="문서와 DB 도구에서 근거를 찾지 못함.",
                citations=[],
                confidence_label="no_evidence",
                tool_calls=[],
            )
        if not answer_text:
            answer_text = _fallback_tool_answer(tool_calls)
        confidence = "grounded" if (tool_calls or citations) else "no_evidence"
        return Answer(
            answer_text=answer_text,
            citations=citations,
            confidence_label=confidence,
            tool_calls=tool_calls,
        )

    def _run_codex(self, prompt: str) -> str:
        with tempfile.NamedTemporaryFile(prefix="rag-codex-answer-", suffix=".txt") as handle:
            command = [
                self.cli_path,
                "exec",
                "--skip-git-repo-check",
                "--ephemeral",
                "--ignore-user-config",
                "--ignore-rules",
                "-s",
                "read-only",
                "-C",
                str(Path.cwd()),
                "-o",
                handle.name,
            ]
            if self.model_name and self.model_name != "codex-chatgpt-oauth":
                command.extend(["-m", self.model_name])
            command.append(prompt)
            completed = subprocess.run(
                command,
                text=True,
                capture_output=True,
                timeout=self.timeout_seconds,
                check=False,
            )
            output_text = Path(handle.name).read_text(encoding="utf-8").strip()

        if completed.returncode != 0:
            stderr_tail = "\n".join(completed.stderr.splitlines()[-8:])
            raise RuntimeError(f"Codex provider failed: {stderr_tail}")
        return output_text or completed.stdout.strip()


def build_grounded_prompt(
    question: str, contexts: list[RetrievedChunk], profile: DomainProfile
) -> str:
    evidence_blocks = []
    for index, chunk in enumerate(contexts, start=1):
        evidence_blocks.append(
            "\n".join(
                [
                    f"[{index}] chunk_id={chunk.id}",
                    f"file={chunk.metadata.get('file_name', '')}",
                    f"section={chunk.section or ''}",
                    f"page={chunk.page or ''}",
                    f"text={chunk.text}",
                ]
            )
        )
    return "\n\n".join(
        [
            f"Domain profile: {profile.name}",
            f"Profile policy: {profile.metadata}",
            f"Question: {question}",
            "Evidence:",
            "\n\n".join(evidence_blocks),
            (
                "Answer in Korean. Use only the evidence. Mention uncertainty if the evidence is "
                "partial. Do not use external knowledge."
            ),
        ]
    )


def build_agentic_prompt(
    question: str, contexts: list[RetrievedChunk], profile: DomainProfile
) -> str:
    grounded_prompt = build_grounded_prompt(question, contexts, profile)
    return "\n\n".join(
        [
            grounded_prompt,
            "Database tools:",
            (
                "- get_alarm_history: 알람 이력이 필요한 질문에 사용\n"
                "- get_sensor_trend: 센서 변화, 추세, 알람 전후 수치가 필요한 질문에 사용\n"
                "- get_maintenance_history: 정비 작업, 점검, 수리 이력이 필요한 질문에 사용"
            ),
            (
                "If the answer depends on alarm, sensor, or maintenance records, call the "
                "appropriate tool before answering."
            ),
        ]
    )


def build_codex_tool_selection_prompt(
    question: str,
    contexts: list[RetrievedChunk],
    profile: DomainProfile,
    tool_registry: DemoToolRegistry,
) -> str:
    return "\n\n".join(
        [
            build_agentic_prompt(question, contexts, profile),
            "Available DB tool schemas:",
            json.dumps(tool_registry.openai_tool_schemas(), ensure_ascii=False),
            (
                "Select DB tools needed to answer the question. Return only JSON with this exact "
                'shape: {"tool_calls":[{"name":"get_alarm_history","arguments":{"asset":"P-101"}}]}. '
                "Use an empty tool_calls array if no DB tool is needed. Do not answer the question yet."
            ),
        ]
    )


def build_codex_tool_answer_prompt(
    question: str,
    contexts: list[RetrievedChunk],
    profile: DomainProfile,
    tool_calls: list[Any],
    tool_outputs: list[str],
) -> str:
    tool_blocks = []
    for index, tool_call in enumerate(tool_calls):
        tool_blocks.append(
            json.dumps(
                {
                    "tool_call": asdict(tool_call),
                    "output": tool_outputs[index] if index < len(tool_outputs) else "",
                },
                ensure_ascii=False,
                default=str,
            )
        )
    return "\n\n".join(
        [
            build_grounded_prompt(question, contexts, profile),
            "Tool execution results:",
            "\n".join(tool_blocks) or "No tool was executed.",
            (
                "Return only the final answer in Korean. Use only the RAG evidence and tool "
                "execution results above. Mention uncertainty when evidence is partial. Mention "
                "the tool name when using DB tool results."
            ),
        ]
    )


def _function_calls(response: Any) -> list[dict[str, Any]]:
    calls = []
    for item in getattr(response, "output", []) or []:
        item_type = _value(item, "type")
        if item_type != "function_call":
            continue
        calls.append(
            {
                "name": str(_value(item, "name")),
                "arguments": _value(item, "arguments") or "{}",
                "call_id": str(_value(item, "call_id")),
            }
        )
    return calls


def _value(item: Any, key: str) -> Any:
    if isinstance(item, dict):
        return item.get(key)
    return getattr(item, key, None)


def _response_output_text(response: Any) -> str:
    text = getattr(response, "output_text", None)
    if text:
        return str(text)
    parts = []
    for item in getattr(response, "output", []) or []:
        if _value(item, "type") != "message":
            continue
        for content in _value(item, "content") or []:
            if _value(content, "type") in {"output_text", "text"}:
                parts.append(str(_value(content, "text") or ""))
    return "\n".join(part for part in parts if part)


def _parse_tool_arguments(arguments: Any) -> dict[str, Any]:
    if isinstance(arguments, dict):
        return arguments
    parsed = json.loads(arguments or "{}")
    if not isinstance(parsed, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    return parsed


def _parse_codex_tool_selection(text: str) -> list[dict[str, Any]]:
    parsed = _parse_json_object(text)
    tool_calls = parsed.get("tool_calls", [])
    if not isinstance(tool_calls, list):
        return []
    normalized = []
    for tool_call in tool_calls:
        if not isinstance(tool_call, dict):
            continue
        name = tool_call.get("name")
        arguments = tool_call.get("arguments") or {}
        if isinstance(name, str) and isinstance(arguments, dict):
            normalized.append({"name": name, "arguments": arguments})
    return normalized


def _parse_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if "\n" in stripped:
            stripped = stripped.split("\n", 1)[1]
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start == -1 or end == -1 or start > end:
            return {}
        parsed = json.loads(stripped[start : end + 1])
    return parsed if isinstance(parsed, dict) else {}


def _fallback_tool_answer(tool_calls: list[Any]) -> str:
    if not tool_calls:
        return "문서와 DB 도구에서 근거를 찾지 못함."
    summaries = []
    for call in tool_calls:
        call_dict = asdict(call)
        summaries.append(
            f"{call_dict['name']} 도구가 {call_dict['row_count']}건을 조회했습니다."
        )
    return " ".join(summaries)


def create_llm_provider(
    provider: str,
    api_key: str = "",
    model_name: str = "",
    codex_cli_path: str = "/Applications/Codex.app/Contents/Resources/codex",
    codex_model: str = "",
    codex_timeout_seconds: int = 120,
) -> LLMProvider:
    normalized = provider.lower()
    if normalized == "mock":
        return MockGroundedLLMProvider()
    if normalized == "openai":
        return OpenAILLMProvider(api_key=api_key, model_name=model_name)
    if normalized == "codex":
        return CodexLLMProvider(
            cli_path=codex_cli_path,
            model_name=codex_model,
            timeout_seconds=codex_timeout_seconds,
        )
    raise ValueError(f"Unsupported LLM provider: {provider}")
