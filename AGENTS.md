# AGENTS.md

<!-- agent-skills:start -->
## Shared Agent Skills

This project uses shared agent-skills via `.agent-skills/`.

Before non-trivial work:
- Read `.agent-skills/skills/using-agent-skills/SKILL.md` to choose the right workflow.
- Start with `spec-driven-development` when requirements are not already nailed down.
- Use `planning-and-task-breakdown` for multi-step work.
- Use `incremental-implementation` + `test-driven-development` for code changes.
- Use `code-review-and-quality` before considering merge-sized changes done.
- Load only the skill files relevant to the current task to avoid context flooding.

Core references:
- `.agent-skills/skills/spec-driven-development/SKILL.md`
- `.agent-skills/skills/test-driven-development/SKILL.md`
- `.agent-skills/skills/code-review-and-quality/SKILL.md`

Project-specific stack, commands, and boundaries belong below this section.
<!-- agent-skills:end -->

## Project Context

- 이 폴더는 RAG 시스템 작업공간입니다. MVP 기준 스택은 Python 3.12.9, FastAPI, Streamlit, SQLite, Chroma, sentence-transformers, OpenAI provider adapter, PostgreSQL demo tool DB입니다.
- 기본 실행 전 `pyenv install 3.12.9`, `python -m venv .venv`, `source .venv/bin/activate`, `pip install -r requirements-dev.txt`를 사용합니다.
- 개발 서버: `uvicorn app.api.main:app --reload`
- UI: `streamlit run app/ui/streamlit_app.py`
- Tool DB demo: `docker compose up -d rag4u-postgres`, `python scripts/seed_demo_tool_db.py`
- 테스트: `pytest`
- 린트: `ruff check .`
- 비밀키, API 키, 원본 데이터, 인덱스 파일처럼 민감하거나 큰 산출물은 저장소에 커밋하지 않습니다.
- RAG 관련 작업은 최소한 수집/청킹/임베딩/검색/생성/평가 경계를 명확히 나누고, 변경 후 재현 가능한 테스트 또는 샘플 질의를 남깁니다.
