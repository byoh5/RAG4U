# Providers

RAG4U는 검색 파이프라인과 답변 생성 provider를 분리합니다.

```text
로컬 검색
  -> 관련 청크
  -> provider 답변 생성
```

## Embedding Provider

기본 임베딩 설정:

```env
APP_EMBEDDING_PROVIDER=sentence-transformers
APP_EMBEDDING_MODEL=intfloat/multilingual-e5-small
```

`intfloat/multilingual-e5-small`은 한국어와 영어를 함께 다루기 좋은 경량 다국어 모델입니다. E5 계열 특성에 맞게 문서 청크는 `passage:`, 질문은 `query:` 형식으로 임베딩합니다.

## Vector Store

기본 벡터 저장소:

```env
APP_VECTOR_BACKEND=chroma
APP_CHROMA_PATH=data/indexes/chroma
```

테스트용 경량 모드:

```bash
APP_VECTOR_BACKEND=memory APP_EMBEDDING_PROVIDER=hash uvicorn app.api.main:app --reload
```

이 모드는 동작 확인용이며 실제 검색 품질 검증에는 적합하지 않습니다.

## LLM Provider

| Provider | 용도 | 외부 전송 |
| --- | --- | --- |
| `mock` | 검색과 citation 확인 | 없음 |
| `openai` | OpenAI API 기반 답변 생성 | 있음 |
| `codex` | ChatGPT/Codex 로그인 기반 실험 | 있음 |

## mock

`mock` provider는 외부 모델을 호출하지 않고 검색된 첫 청크를 바탕으로 답변 형식을 만듭니다.

```json
{
  "provider": "mock",
  "allow_external_context": false
}
```

검색 품질, citation 표시, UI 동작을 확인할 때 사용합니다.

## openai

OpenAI API key 기반 provider입니다.

```env
OPENAI_API_KEY=<your-openai-api-key>
OPENAI_MODEL=gpt-4o-mini
```

요청에는 외부 전송 동의가 필요합니다.

```json
{
  "provider": "openai",
  "allow_external_context": true
}
```

## codex

`codex` provider는 로컬 Codex CLI를 호출해 현재 로그인된 ChatGPT/Codex 계정으로 답변을 생성하는 실험 기능입니다.

```bash
/Applications/Codex.app/Contents/Resources/codex login status
```

정상 로그인 예:

```text
Logged in using ChatGPT
```

설정:

```env
CODEX_CLI_PATH=/Applications/Codex.app/Contents/Resources/codex
CODEX_MODEL=
CODEX_TIMEOUT_SECONDS=120
```

요청:

```json
{
  "provider": "codex",
  "allow_external_context": true
}
```

!!! warning "실험 기능"
    `codex` provider는 표준 OpenAI API 경로가 아닙니다. 가능성 검증용으로 사용하고, 제품/팀 운영에서는 OpenAI API key 또는 승인된 사내 provider를 권장합니다.

## 보안 비교

| 항목 | mock | openai | codex |
| --- | --- | --- | --- |
| 원본 문서 전체 전송 | 없음 | 없음 | 없음 |
| 검색된 청크 전송 | 없음 | 있음 | 있음 |
| API key 필요 | 없음 | 있음 | 없음 |
| ChatGPT/Codex 로그인 사용 | 없음 | 없음 | 있음 |
| 운영 안정성 | 높음 | 높음 | 실험적 |
