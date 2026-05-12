from __future__ import annotations

from dataclasses import asdict

from fastapi import FastAPI, HTTPException

from app.api.schemas import (
    DocumentRegisterRequest,
    EvaluationRunRequest,
    ProfileRequest,
    QueryRequest,
    ReindexRequest,
)
from app.core.models import DomainProfile
from app.core.services import AppServices, create_services
from app.evaluation.evaluator import EvaluationRunner
from app.generation.providers import ExternalContextNotAllowed

app = FastAPI(title="Local RAG MVP", version="0.1.0")
_services: AppServices | None = None


def services() -> AppServices:
    global _services
    if _services is None:
        _services = create_services()
    return _services


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/documents")
def register_documents(request: DocumentRegisterRequest):
    try:
        summary = services().indexer.register_path(
            request.path,
            domain_profile=request.domain_profile,
            recursive=request.recursive,
            force=request.force,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return asdict(summary)


@app.post("/documents/reindex")
def reindex_documents(request: ReindexRequest):
    summary = services().indexer.reindex(
        document_ids=request.document_ids,
        force=request.force,
    )
    return asdict(summary)


@app.get("/documents")
def list_documents():
    return {"documents": services().db.list_documents()}


@app.post("/query")
def query(request: QueryRequest):
    try:
        result = services().query_service(provider=request.provider).ask(
            question=request.question,
            domain_profile=request.domain_profile,
            top_k=request.top_k,
            allow_external_context=request.allow_external_context,
            enable_tools=request.enable_tools,
        )
    except ExternalContextNotAllowed as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return asdict(result)


@app.get("/query/{query_id}")
def get_query(query_id: str):
    result = services().db.get_query_answer(query_id)
    if not result:
        raise HTTPException(status_code=404, detail="Query not found")
    return result


@app.get("/providers")
def list_providers():
    settings = services().settings
    return {
        "llm_providers": [
            {
                "name": "openai",
                "requires_external_context": True,
                "configured": bool(settings.openai_api_key and settings.openai_model),
                "model": settings.openai_model,
                "supports_tools": True,
            },
            {
                "name": "mock",
                "requires_external_context": False,
                "configured": True,
                "model": "mock-grounded",
                "supports_tools": False,
            },
            {
                "name": "codex",
                "requires_external_context": True,
                "configured": True,
                "model": settings.codex_model or "codex-chatgpt-oauth",
                "supports_tools": True,
            },
        ],
        "embedding_provider": {
            "name": settings.embedding_provider,
            "model": settings.embedding_model,
        },
    }


@app.get("/tools")
def list_tools():
    return {"tools": services().tool_registry.list_tools()}


@app.get("/tools/db/status")
def tool_db_status():
    return services().tool_registry.db_status()


@app.get("/profiles")
def list_profiles():
    return {"profiles": [asdict(profile) for profile in services().profiles.list_profiles()]}


@app.post("/profiles")
def upsert_profile(request: ProfileRequest):
    profile = DomainProfile(
        name=request.name,
        description=request.description,
        metadata=request.metadata,
    )
    services().profiles.upsert_profile(profile)
    return asdict(profile)


@app.post("/eval/run")
def run_eval(request: EvaluationRunRequest):
    runner = EvaluationRunner(
        db=services().db,
        retriever=services().retriever,
        profiles=services().profiles,
        evaluation_path=request.path or services().settings.evaluation_path,
    )
    return runner.run(top_k=request.top_k)
