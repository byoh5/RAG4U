# RAG4U

로컬 문서를 색인하고, 검색된 근거만 외부 LLM에 전달해 출처가 붙은 답변을 생성하는 범용 RAG MVP입니다. 공개 문서 사이트 이름은 **RAG4U**입니다.

## Stack

- Python 3.12.9
- FastAPI API
- Streamlit UI
- SQLite metadata store
- Chroma vector store
- `sentence-transformers` local embeddings
- OpenAI LLM provider adapter

## Setup

```bash
pyenv install 3.12.9
pyenv local 3.12.9
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

Fill `OPENAI_API_KEY` and `OPENAI_MODEL` in `.env` before using the OpenAI answer generator.

## Run

API 서버:

```bash
uvicorn app.api.main:app --host 127.0.0.1 --port 8010
```

Streamlit UI:

```bash
APP_API_BASE_URL=http://127.0.0.1:8010 streamlit run app/ui/streamlit_app.py --server.port 8502
```

Open the UI at `http://localhost:8502`.

## Sample Data

```bash
python scripts/ingest_sample.py
python scripts/run_eval.py
```

The sample documents live in `data/samples/manual` and `data/samples/policy`.

## API

- `POST /documents`: register and index a folder
- `POST /documents/reindex`: reindex all or selected documents
- `GET /documents`: list documents and indexing status
- `POST /query`: retrieve evidence and generate a grounded answer
- `GET /query/{id}`: fetch a previous answer
- `GET /providers`: list configured provider options
- `GET /profiles`: list domain profiles
- `POST /profiles`: create or update a profile
- `POST /eval/run`: run evaluation cases

External LLM calls require `allow_external_context=true` for each API request. The Streamlit UI stores that consent in the current session.

## Experimental Codex Provider

This project can call the local Codex CLI as `provider="codex"` for possibility testing with your logged-in ChatGPT/Codex account.

```bash
/Applications/Codex.app/Contents/Resources/codex login status
```

The provider sends retrieved RAG chunks to Codex through `codex exec`, so it still requires `allow_external_context=true`. This is experimental and not the standard OpenAI API path.

For lightweight local smoke tests without Chroma or sentence-transformers, run with:

```bash
APP_VECTOR_BACKEND=memory APP_EMBEDDING_PROVIDER=hash uvicorn app.api.main:app --reload
```

## Verification

```bash
pytest
ruff check .
```

## RAG4U Docs Site

RAG4U also includes a public documentation site built with MkDocs Material.

Preview locally:

```bash
mkdocs serve
```

If local `watchdog` installation is blocked on macOS, build and serve the static output instead:

```bash
mkdocs build --strict
python -m http.server 8011 --directory site
```

Build strictly:

```bash
mkdocs build --strict
```

The static site is generated into `site/`, which is ignored by git.

## GitHub Pages

The workflow at `.github/workflows/docs.yml` builds and deploys the MkDocs site to GitHub Pages.

Before publishing:

1. Create a GitHub repository.
2. Push this project to the `main` branch.
3. In repository settings, set Pages source to `GitHub Actions`.
4. Confirm the `Deploy RAG4U Docs` workflow succeeds.

GitHub Pages publishes the documentation site only. The FastAPI and Streamlit RAG app still runs locally or on a separate server.

## Data Policy

User documents, SQLite runtime data, and Chroma indexes are local-only runtime artifacts and are ignored by git.
