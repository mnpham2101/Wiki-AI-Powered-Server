from langchain_core.prompts import ChatPromptTemplate

from ai_service.retrieval import RetrievedChunk

NOT_FOUND = "I don't know based on the provided documents."

SYSTEM = (
    "You answer questions for the AI Harness using ONLY the context in the user's message.\n"
    "Rules:\n"
    "1. Use only facts that appear in the context. Do not use outside knowledge.\n"
    "2. After each fact, cite the tag of the context block it came from, e.g. [D1] or [K1].\n"
    f"3. If the context does not contain the answer, reply exactly: {NOT_FOUND}\n"
    "Format: a short answer (1-3 sentences), then a line 'Sources:' listing the tags you used."
)

HUMAN = (
    "Context:\n{context}\n\n"
    "Question: {question}\n\n"
    f"Reminder: answer only from the context above and cite tags like [D1]. If the answer is not there, reply: {NOT_FOUND}"
)

RAG_PROMPT = ChatPromptTemplate.from_messages([("system", SYSTEM), ("human", HUMAN)])


def format_context(chunks: list[RetrievedChunk]) -> tuple[str, list[dict]]:
    """Tag each chunk [D<n>] (user document) or [K<n>] (core knowledge); return context text and sources."""
    blocks: list[str] = []
    sources: list[dict] = []
    counters = {"D": 0, "K": 0}
    for c in chunks:
        m = c.metadata
        prefix = "K" if m.get("owner_type") == "core" else "D"
        counters[prefix] += 1
        label = f"{prefix}{counters[prefix]}"
        blocks.append(
            f"[{label}] source={m.get('source', '')} version={m.get('version', 0)} section={m.get('section', '')}\n"
            f"{c.content}"
        )
        sources.append({
            "label": label,
            "doc_id": m.get("doc_id", ""),
            "version": int(m.get("version", 0)),
            "source": m.get("source", ""),
            "chunk_index": int(m.get("chunk_index", 0)),
        })
    return "\n\n".join(blocks), sources
