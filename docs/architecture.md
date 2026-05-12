# Architecture

## Flow

```text
Folder path
  -> file scanner
  -> parser
  -> chunker
  -> local embedding provider
  -> Chroma vector store + SQLite metadata store
  -> retriever
  -> prompt builder
  -> LLM provider
  -> grounded answer with citations
```

## Storage

- SQLite stores document, chunk, query, answer, and profile metadata.
- Chroma stores chunk vectors and lookup metadata.
- Runtime paths default to `data/app.sqlite` and `data/indexes/chroma`.

## Boundaries

- Parsers return normalized text sections with source location metadata.
- Chunking preserves source metadata and adds chunk ids.
- Embedding providers implement `embed(texts) -> vectors`.
- LLM providers implement `generate(question, contexts, profile, options) -> Answer`.
- API and UI never read provider secrets directly beyond settings loading.

## Privacy

The index and source documents remain local. OpenAI receives only retrieved chunks, and requests are rejected unless the caller explicitly sets `allow_external_context=true`.
