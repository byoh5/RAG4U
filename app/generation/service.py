from __future__ import annotations

import time

from app.core.database import Database
from app.core.models import QueryResult
from app.generation.providers import LLMProvider
from app.profiles.manager import ProfileManager
from app.retrieval.retriever import RetrievalService


class QueryService:
    def __init__(
        self,
        db: Database,
        retriever: RetrievalService,
        profiles: ProfileManager,
        llm_provider: LLMProvider,
    ):
        self.db = db
        self.retriever = retriever
        self.profiles = profiles
        self.llm_provider = llm_provider

    def ask(
        self,
        question: str,
        domain_profile: str = "general",
        top_k: int = 5,
        allow_external_context: bool = False,
    ) -> QueryResult:
        started = time.perf_counter()
        profile = self.profiles.get_profile(domain_profile)
        retrieved = self.retriever.retrieve(question, top_k=top_k)

        if not retrieved:
            latency_ms = int((time.perf_counter() - started) * 1000)
            query_id = self.db.save_query_answer(
                question=question,
                provider=self.llm_provider.provider_name,
                model=self.llm_provider.model_name,
                domain_profile=profile.name,
                latency_ms=latency_ms,
                answer_text="문서에서 근거를 찾지 못함.",
                citations=[],
                confidence_label="no_evidence",
            )
            return QueryResult(
                query_id=query_id,
                answer_text="문서에서 근거를 찾지 못함.",
                citations=[],
                confidence_label="no_evidence",
                retrieved_chunks=[],
                provider=self.llm_provider.provider_name,
                model=self.llm_provider.model_name,
                latency_ms=latency_ms,
            )

        answer = self.llm_provider.generate(
            question=question,
            contexts=retrieved,
            profile=profile,
            allow_external_context=allow_external_context,
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        query_id = self.db.save_query_answer(
            question=question,
            provider=self.llm_provider.provider_name,
            model=self.llm_provider.model_name,
            domain_profile=profile.name,
            latency_ms=latency_ms,
            answer_text=answer.answer_text,
            citations=answer.citations,
            confidence_label=answer.confidence_label,
        )
        return QueryResult(
            query_id=query_id,
            answer_text=answer.answer_text,
            citations=answer.citations,
            confidence_label=answer.confidence_label,
            retrieved_chunks=retrieved,
            provider=self.llm_provider.provider_name,
            model=self.llm_provider.model_name,
            latency_ms=latency_ms,
        )
