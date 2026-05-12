from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.database import Database
from app.profiles.manager import ProfileManager
from app.retrieval.retriever import RetrievalService


@dataclass(frozen=True)
class EvaluationCase:
    id: str
    question: str
    expected_sources: list[str]
    expected_answer_points: list[str]
    must_not_include: list[str]
    domain_profile: str


class EvaluationRunner:
    def __init__(
        self,
        db: Database,
        retriever: RetrievalService,
        profiles: ProfileManager,
        evaluation_path: str,
    ):
        self.db = db
        self.retriever = retriever
        self.profiles = profiles
        self.evaluation_path = evaluation_path

    def load_cases(self) -> list[EvaluationCase]:
        path = Path(self.evaluation_path)
        if not path.exists():
            raise FileNotFoundError(f"Evaluation file does not exist: {path}")
        cases: list[EvaluationCase] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            data = json.loads(line)
            cases.append(
                EvaluationCase(
                    id=data["id"],
                    question=data["question"],
                    expected_sources=list(data.get("expected_sources", [])),
                    expected_answer_points=list(data.get("expected_answer_points", [])),
                    must_not_include=list(data.get("must_not_include", [])),
                    domain_profile=data.get("domain_profile", "general"),
                )
            )
        return cases

    def run(self, top_k: int = 5) -> dict[str, Any]:
        cases = self.load_cases()
        results = []
        retrieval_hits = 0
        abstention_hits = 0
        abstention_total = 0

        for case in cases:
            self.profiles.get_profile(case.domain_profile)
            retrieved = self.retriever.retrieve(case.question, top_k=top_k)
            file_names = [str(chunk.metadata.get("file_name", "")) for chunk in retrieved]
            has_expected = (
                any(expected in file_names for expected in case.expected_sources)
                if case.expected_sources
                else not retrieved
            )
            if case.expected_sources and has_expected:
                retrieval_hits += 1
            if not case.expected_sources:
                abstention_total += 1
                if not retrieved:
                    abstention_hits += 1
            results.append(
                {
                    "id": case.id,
                    "question": case.question,
                    "expected_sources": case.expected_sources,
                    "retrieved_sources": file_names,
                    "retrieval_hit": has_expected,
                }
            )

        retrieval_total = sum(1 for case in cases if case.expected_sources)
        return {
            "case_count": len(cases),
            "retrieval_top_k_success_rate": (
                retrieval_hits / retrieval_total if retrieval_total else 0.0
            ),
            "abstention_success_rate": (
                abstention_hits / abstention_total if abstention_total else 0.0
            ),
            "results": results,
        }
