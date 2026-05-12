from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DocumentRegisterRequest(BaseModel):
    path: str
    domain_profile: str = "general"
    recursive: bool = True
    force: bool = False


class ReindexRequest(BaseModel):
    document_ids: list[str] | None = None
    force: bool = False


class QueryRequest(BaseModel):
    question: str = Field(min_length=1)
    domain_profile: str = "general"
    provider: str = "openai"
    top_k: int = Field(default=5, ge=1, le=20)
    allow_external_context: bool = False
    enable_tools: bool = False


class ProfileRequest(BaseModel):
    name: str = Field(min_length=1)
    description: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvaluationRunRequest(BaseModel):
    path: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class ApiError(BaseModel):
    detail: str
