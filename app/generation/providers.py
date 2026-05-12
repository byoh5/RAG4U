from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Protocol

from app.core.models import Answer, Citation, DomainProfile, RetrievedChunk


class ExternalContextNotAllowed(PermissionError):
    pass


class LLMProvider(Protocol):
    provider_name: str
    model_name: str
    requires_external_context: bool

    def generate(
        self,
        question: str,
        contexts: list[RetrievedChunk],
        profile: DomainProfile,
        allow_external_context: bool,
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


class OpenAILLMProvider:
    provider_name = "openai"
    requires_external_context = True

    def __init__(self, api_key: str, model_name: str):
        self.api_key = api_key
        self.model_name = model_name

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


class CodexLLMProvider:
    provider_name = "codex"
    requires_external_context = True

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
            answer_text = Path(handle.name).read_text(encoding="utf-8").strip()

        if completed.returncode != 0:
            stderr_tail = "\n".join(completed.stderr.splitlines()[-8:])
            raise RuntimeError(f"Codex provider failed: {stderr_tail}")
        if not answer_text:
            answer_text = completed.stdout.strip()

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
