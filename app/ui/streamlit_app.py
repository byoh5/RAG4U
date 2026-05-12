from __future__ import annotations

import os

import requests
import streamlit as st

API_BASE_URL = os.getenv("APP_API_BASE_URL", "http://localhost:8000")


def api_get(path: str):
    response = requests.get(f"{API_BASE_URL}{path}", timeout=60)
    response.raise_for_status()
    return response.json()


def api_post(path: str, payload: dict):
    response = requests.post(f"{API_BASE_URL}{path}", json=payload, timeout=300)
    response.raise_for_status()
    return response.json()


st.set_page_config(page_title="Local RAG MVP", layout="wide")
st.title("Local RAG MVP")

tab_docs, tab_query, tab_settings, tab_eval = st.tabs(
    ["Documents", "Question", "Settings", "Evaluation"]
)

with tab_docs:
    st.subheader("Document Management")
    folder_path = st.text_input("Folder path", value="data/samples")
    profiles = api_get("/profiles").get("profiles", [])
    profile_names = [profile["name"] for profile in profiles] or ["general"]
    domain_profile = st.selectbox("Domain profile", profile_names, index=0)
    recursive = st.checkbox("Recursive", value=True)
    force = st.checkbox("Force reindex", value=False)
    if st.button("Index folder"):
        try:
            result = api_post(
                "/documents",
                {
                    "path": folder_path,
                    "domain_profile": domain_profile,
                    "recursive": recursive,
                    "force": force,
                },
            )
            st.success(
                f"Indexed {result['indexed']}, skipped {result['skipped']}, failed {result['failed']}"
            )
            st.dataframe(result["documents"], use_container_width=True)
        except requests.HTTPError as exc:
            st.error(exc.response.text)

    if st.button("Refresh documents"):
        st.session_state["documents"] = api_get("/documents").get("documents", [])
    documents = st.session_state.get("documents") or api_get("/documents").get("documents", [])
    st.dataframe(documents, use_container_width=True)

with tab_query:
    st.subheader("Ask with Evidence")
    providers = api_get("/providers")
    llm_names = [provider["name"] for provider in providers["llm_providers"]]
    selected_provider = st.selectbox("Provider", llm_names, index=0)
    selected_profile = st.selectbox("Profile", profile_names, index=0, key="query_profile")
    top_k = st.slider("Top K", min_value=1, max_value=20, value=5)
    selected_provider_meta = next(
        (
            provider
            for provider in providers["llm_providers"]
            if provider["name"] == selected_provider
        ),
        {},
    )
    supports_tools = bool(selected_provider_meta.get("supports_tools"))
    enable_tools = st.checkbox(
        "Use DB tools for alarm, sensor trend, and maintenance history",
        value=False,
        disabled=not supports_tools,
    )
    if enable_tools:
        tool_status = api_get("/tools/db/status")
        if tool_status.get("connected"):
            st.caption(f"DB tools connected: {tool_status.get('tables', {})}")
        else:
            st.warning(f"DB tools are not connected: {tool_status.get('error', 'unknown error')}")
    elif not supports_tools:
        st.caption("DB tools are available only with the openai or codex provider.")
    allow_external = st.checkbox(
        "Allow sending retrieved document chunks and DB tool results to this external provider for this session",
        value=st.session_state.get("allow_external_context", False),
    )
    st.session_state["allow_external_context"] = allow_external
    requires_external = bool(selected_provider_meta.get("requires_external_context"))
    if requires_external and not allow_external:
        st.warning(
            f"`{selected_provider}` provider requires this consent because retrieved RAG chunks "
            "will be sent outside the local app."
        )
    question = st.text_area("Question", height=120)
    ask_disabled = requires_external and not allow_external
    if st.button("Ask", disabled=ask_disabled) and question.strip():
        try:
            result = api_post(
                "/query",
                {
                    "question": question,
                    "domain_profile": selected_profile,
                    "provider": selected_provider,
                    "top_k": top_k,
                    "allow_external_context": allow_external,
                    "enable_tools": enable_tools,
                },
            )
            st.markdown(result["answer_text"])
            st.caption(
                f"{result['confidence_label']} | {result['provider']}:{result['model']} | "
                f"{result['latency_ms']} ms"
            )
            if result.get("tool_calls"):
                st.subheader("Tool calls")
                for tool_call in result["tool_calls"]:
                    label = (
                        f"{tool_call['name']} | {tool_call['status']} | "
                        f"{tool_call['row_count']} rows | {tool_call['latency_ms']} ms"
                    )
                    with st.expander(label):
                        st.json(tool_call.get("arguments") or {})
                        if tool_call.get("error"):
                            st.error(tool_call["error"])
                        preview = tool_call.get("result_preview")
                        if isinstance(preview, list) and preview:
                            st.dataframe(preview, use_container_width=True)
                        elif preview:
                            st.write(preview)
            st.subheader("Citations")
            for citation in result["citations"]:
                with st.expander(
                    f"{citation['file_name']} / {citation.get('section') or 'section unknown'}"
                ):
                    st.write(citation["snippet"])
                    st.caption(citation["source_path"])
        except requests.HTTPError as exc:
            st.error(exc.response.text)

with tab_settings:
    st.subheader("Runtime Settings")
    st.json(api_get("/providers"))
    st.subheader("Profiles")
    st.dataframe(api_get("/profiles").get("profiles", []), use_container_width=True)

with tab_eval:
    st.subheader("Evaluation")
    eval_path = st.text_input("Evaluation file", value="data/evaluation/evaluation_cases.jsonl")
    eval_top_k = st.slider("Evaluation Top K", min_value=1, max_value=20, value=5)
    if st.button("Run evaluation"):
        try:
            result = api_post("/eval/run", {"path": eval_path, "top_k": eval_top_k})
            st.metric("Retrieval top-k success", f"{result['retrieval_top_k_success_rate']:.0%}")
            st.metric("Abstention success", f"{result['abstention_success_rate']:.0%}")
            st.dataframe(result["results"], use_container_width=True)
        except requests.HTTPError as exc:
            st.error(exc.response.text)
