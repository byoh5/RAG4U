from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.services import create_services
from app.evaluation.evaluator import EvaluationRunner


def main() -> None:
    services = create_services()
    runner = EvaluationRunner(
        db=services.db,
        retriever=services.retriever,
        profiles=services.profiles,
        evaluation_path=services.settings.evaluation_path,
    )
    print(json.dumps(runner.run(top_k=services.settings.top_k), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
