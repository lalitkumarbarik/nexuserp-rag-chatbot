"""Streamlit RAG Chatbot for Enterprise Software Development (ERP Domain).

Uses OpenAI `text-embedding-3-small` + FAISS for retrieval and `deepseek-chat`
for strictly grounded answers, with a built-in 3-page document & chunk viewer.
Ready to run locally and deploy directly to Streamlit Community Cloud.
"""

import os

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import streamlit as st
from dotenv import load_dotenv
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.prompts import PromptTemplate
from langchain_deepseek import ChatDeepSeek
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from erp_document import DOCUMENT_TITLE, ERP_PAGES, get_erp_documents, get_full_document_markdown

load_dotenv(override=False)

EMBEDDING_MODEL = "text-embedding-3-small"
CHAT_MODEL = "deepseek-chat"
CHUNK_SIZE = 750
CHUNK_OVERLAP = 120
DEFAULT_TOP_K = 4

SAMPLE_QUESTIONS = [
    "How does NexusERP handle posted journal entry corrections and cross-module transactions?",
    "What are the API rate limits and when must we use the Async Batch Job API?",
    "Does NexusERP v4.2 support LIFO inventory valuation, and what is the 3-dress-rehearsal rule?",
    "Which permissions cannot be held by the same user under SOX Segregation of Duties?",
    "When does the Month-End Close Freeze happen, and what is the Severity 1 response SLA?",
    "Does NexusERP use SAP ABAP transports for custom extensions?",
]

ERP_RAG_TEMPLATE = """You are an expert Enterprise Software Development (ERP) assistant for NexusERP v4.2.

CONTEXT EXCERPTS FROM THE OFFICIAL PLAYBOOK:
{context}

QUESTION:
{question}

INSTRUCTIONS:
1. Answer the question using ONLY the context excerpts above. Do NOT use outside knowledge or invent policies, numbers, or features.
2. Cite the page number(s) inline like [Page 1], [Page 2], or [Page 3] for every fact you state.
3. If the answer is genuinely not present in the context excerpts, reply clearly:
   "I cannot find that in the NexusERP v4.2 playbook."
"""


def _read_secret(name: str) -> str:
    """Read an API key from environment variables or Streamlit Cloud secrets."""
    env_val = os.getenv(name, "").strip()
    if env_val:
        return env_val
    try:
        secret_val = str(st.secrets.get(name, "")).strip()
        if secret_val:
            os.environ[name] = secret_val
            return secret_val
    except Exception:
        pass
    return ""


def _ensure_api_keys() -> tuple[str, str]:
    """Ensure both OPENAI_API_KEY and DEEPSEEK_API_KEY are available."""
    openai_key = _read_secret("OPENAI_API_KEY")
    deepseek_key = _read_secret("DEEPSEEK_API_KEY")
    return openai_key, deepseek_key


def split_erp_documents() -> list[Document]:
    """Split the hardcoded 3-page ERP playbook into indexed Document chunks."""
    raw_docs = get_erp_documents()
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n### ", "\n## ", "\n\n", "\n", " "],
    )
    chunks = splitter.split_documents(raw_docs)
    for idx, chunk in enumerate(chunks, start=1):
        chunk.metadata["chunk_id"] = idx
    return chunks


@st.cache_resource(show_spinner="Chunking 3-page ERP playbook and indexing FAISS...")
def build_vectorstore() -> tuple[FAISS, list[Document]]:
    """Index the chunked 3-page ERP document in FAISS using OpenAI embeddings."""
    chunks = split_erp_documents()
    embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL)
    vectorstore = FAISS.from_documents(chunks, embeddings)
    return vectorstore, chunks


def format_context(docs: list[Document]) -> str:
    """Format retrieved chunks with page and chunk IDs for the prompt."""
    sections = []
    for doc in docs:
        page = doc.metadata.get("page", "?")
        chunk_id = doc.metadata.get("chunk_id", "?")
        sections.append(f"[Page {page} | Chunk {chunk_id}]\n{doc.page_content}")
    return "\n\n---\n\n".join(sections)


def answer_question(vectorstore: FAISS, question: str, top_k: int) -> tuple[str, list[Document]]:
    """Retrieve top-k FAISS chunks and generate a strictly grounded DeepSeek answer."""
    retriever = vectorstore.as_retriever(search_kwargs={"k": top_k})
    retrieved_docs = retriever.invoke(question)
    context_text = format_context(retrieved_docs)

    prompt = PromptTemplate.from_template(ERP_RAG_TEMPLATE).format(
        context=context_text,
        question=question,
    )
    llm = ChatDeepSeek(model=CHAT_MODEL, temperature=0.0, max_tokens=650)
    response = llm.invoke(prompt)
    content = response.content if isinstance(response.content, str) else str(response.content)
    return content.strip(), retrieved_docs


def render_retrieved_sources(sources: list[dict[str, str | int]]) -> None:
    """Render an expander showing exact retrieved chunks for grounding verification."""
    if not sources:
        return
    with st.expander(f"Verify grounding: {len(sources)} retrieved FAISS chunk(s)", expanded=False):
        for src in sources:
            st.markdown(f"**Page {src['page']} — Chunk #{src['chunk_id']}**")
            st.code(str(src["content"]), language="markdown")


def render_chat_tab(vectorstore: FAISS, top_k: int) -> None:
    """Render the interactive ERP RAG chat interface."""
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "pending_question" not in st.session_state:
        st.session_state.pending_question = None

    st.caption(
        "Try one of these sample questions (including the last one, which is out of scope to test refusal):"
    )
    cols = st.columns(2)
    for idx, sample in enumerate(SAMPLE_QUESTIONS):
        with cols[idx % 2]:
            if st.button(sample, key=f"sample_q_{idx}", use_container_width=True):
                st.session_state.pending_question = sample

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                render_retrieved_sources(msg.get("sources", []))

    typed_question = st.chat_input("Ask anything about NexusERP v4.2 architecture, extensions, SOX, or SLAs...")
    question = typed_question or st.session_state.pending_question
    st.session_state.pending_question = None

    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            with st.spinner("Searching FAISS and generating grounded answer via deepseek-chat..."):
                answer, docs = answer_question(vectorstore, question, top_k)
            sources = [
                {
                    "page": int(d.metadata.get("page", 0)),
                    "chunk_id": int(d.metadata.get("chunk_id", 0)),
                    "content": d.page_content,
                }
                for d in docs
            ]
            st.markdown(answer)
            render_retrieved_sources(sources)

        st.session_state.messages.append(
            {"role": "assistant", "content": answer, "sources": sources}
        )


def render_document_tab(chunks: list[Document]) -> None:
    """Render the full 3-page hardcoded document and indexed FAISS chunks."""
    st.subheader(DOCUMENT_TITLE)
    st.info(
        f"Indexed into FAISS as **{len(chunks)} chunks** across **{len(ERP_PAGES)} pages** "
        f"(chunk size: {CHUNK_SIZE} chars, overlap: {CHUNK_OVERLAP} chars)."
    )

    view_mode = st.radio(
        "View mode",
        ["By Page (Pages 1–3)", "Full 3-Page Document", "Indexed FAISS Chunks"],
        horizontal=True,
    )

    if view_mode == "By Page (Pages 1–3)":
        selected_page = st.selectbox(
            "Select page",
            options=[int(p["page"]) for p in ERP_PAGES],
            format_func=lambda num: str(ERP_PAGES[num - 1]["title"]),
        )
        page_data = ERP_PAGES[selected_page - 1]
        st.markdown(str(page_data["content"]))
    elif view_mode == "Full 3-Page Document":
        st.markdown(get_full_document_markdown())
    else:
        search_filter = st.text_input("Filter chunks by keyword (optional)", "")
        filtered = [
            c for c in chunks if search_filter.strip().lower() in c.page_content.lower()
        ]
        st.caption(f"Showing {len(filtered)} of {len(chunks)} indexed chunks.")
        for chunk in filtered:
            page = chunk.metadata.get("page", "?")
            chunk_id = chunk.metadata.get("chunk_id", "?")
            with st.expander(f"Chunk #{chunk_id} — Page {page} ({len(chunk.page_content)} chars)", expanded=True):
                st.markdown(chunk.page_content)


def main() -> None:
    """Entry point for the Streamlit ERP RAG chatbot."""
    st.set_page_config(
        page_title="NexusERP v4.2 RAG Assistant",
        page_icon="🏢",
        layout="wide",
    )

    st.title("🏢 Enterprise Software Development (ERP) RAG Chatbot")
    st.markdown(
        f"Grounded Q&A over a hardcoded 3-page **NexusERP v4.2** playbook using "
        f"`{EMBEDDING_MODEL}` + **FAISS** + `{CHAT_MODEL}`."
    )

    openai_key, deepseek_key = _ensure_api_keys()

    with st.sidebar:
        st.header("RAG Configuration")
        st.markdown(f"- **Embeddings:** `{EMBEDDING_MODEL}`")
        st.markdown(f"- **LLM:** `{CHAT_MODEL}`")
        st.markdown("- **Vector Store:** `FAISS` (in-memory)")
        st.markdown(f"- **Document:** 3 hardcoded pages ({len(ERP_PAGES)} sections)")
        top_k = st.slider("Retrieved chunks (`k`)", min_value=1, max_value=8, value=DEFAULT_TOP_K)
        if st.button("Clear Chat History", use_container_width=True):
            st.session_state.messages = []
            st.rerun()

        st.divider()
        st.caption(
            "Keys are loaded from `.env` locally or `st.secrets` on Streamlit Community Cloud."
        )

    missing = []
    if not openai_key:
        missing.append("OPENAI_API_KEY")
    if not deepseek_key:
        missing.append("DEEPSEEK_API_KEY")

    if missing:
        st.error(
            f"Missing required API key(s): **{', '.join(missing)}**.\n\n"
            "- **Locally:** add them to `.env` in this folder.\n"
            "- **Streamlit Cloud:** add them under **App settings → Secrets** in TOML format:\n"
            '  ```toml\n  OPENAI_API_KEY = "sk-..."\n  DEEPSEEK_API_KEY = "sk-..."\n  ```'
        )
        st.stop()

    chunks = split_erp_documents()
    vectorstore: FAISS | None = None
    index_error: str | None = None
    try:
        vectorstore, chunks = build_vectorstore()
    except Exception as exc:
        index_error = str(exc)

    chat_tab, doc_tab = st.tabs(["💬 ERP RAG Chatbot", "📄 View 3-Page Document & Chunks"])
    with chat_tab:
        if index_error or vectorstore is None:
            st.error(
                "Could not build the FAISS index with `text-embedding-3-small`. "
                "Please verify your `OPENAI_API_KEY` in `.env` (local) or **App settings → Secrets** (Streamlit Cloud), "
                "then reboot/rerun the app.\n\n"
                f"Details: `{index_error}`"
            )
        else:
            render_chat_tab(vectorstore, top_k)
    with doc_tab:
        render_document_tab(chunks)


if __name__ == "__main__":
    main()
