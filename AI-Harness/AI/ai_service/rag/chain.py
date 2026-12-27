import logging

from langchain_core.output_parsers import StrOutputParser

from ai_service.rag.prompt import NOT_FOUND, RAG_PROMPT, format_context
from ai_service.retrieval import retrieve

log = logging.getLogger("ai.rag")


def build_rag_chain(llm):
    """Steps 2-4 of rag-with-langchain §1.5: prompt | llm | StrOutputParser()."""
    return RAG_PROMPT | llm | StrOutputParser()


def _preview(text: str, n: int = 80) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= n else flat[: n - 3] + "..."


def answer_question(user_id: str, question: str, strategy: str = "dense", k: int = 4, *,
                    llm, client=None, embedding_function=None) -> dict:
    log.info("event=rag.query user=%s strategy=%s k=%d question_chars=%d", user_id, strategy, k, len(question))
    chunks = retrieve(user_id, question, strategy, k, client=client, embedding_function=embedding_function)
    if not chunks:
        log.info("event=rag.answer user=%s sources=0 reason=no_context", user_id)
        return {"answer": NOT_FOUND, "sources": []}

    context, sources = format_context(chunks)
    labels = ",".join(f"{s['label']}={c.metadata.get('chunk_id', '')}" for s, c in zip(sources, chunks))
    log.info("event=rag.context user=%s labels=%s chars=%d", user_id, labels, len(context))

    answer = build_rag_chain(llm).invoke({"context": context, "question": question})
    log.info('event=rag.answer user=%s sources=%d answer_chars=%d preview="%s"',
             user_id, len(sources), len(answer), _preview(answer))
    return {"answer": answer, "sources": sources}
