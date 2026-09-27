"""LangChain LCEL Pipeline for ASPICE RAG."""
from __future__ import annotations

import logging
import os
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_google_genai import ChatGoogleGenerativeAI

from .langchain_adapter import LangChainHybridRetriever
from .retriever import HybridRetriever

log = logging.getLogger(__name__)


def format_docs(docs):
    """Format danh sách Document thành chuỗi văn bản có đánh số [1], [2]..."""
    if not docs:
        return "No relevant documents found."
    formatted = []
    for idx, doc in enumerate(docs, start=1):
        source = doc.metadata.get("source", "Unknown")
        heading = doc.metadata.get("heading_path", "")
        formatted.append(f"[{idx}] Source: {source} ({heading})\n{doc.page_content}")
    return "\n\n".join(formatted)


def create_langchain_rag_chain(
    native_retriever: HybridRetriever,
    workspace_id: str,
    process_id: str = "",
    k: int = 5,
):
    
    # 1. Lấy model và API Key
    model_name = os.getenv("GEMINI_CHAT_MODEL", "gemini-3.8-flash")
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set in .env")

    llm = ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        temperature=0.1,
    )

    # 2. Khởi tạo Retriever Adapter
    lc_retriever = LangChainHybridRetriever(
        retriever=native_retriever,
        workspace_id=workspace_id,
        process_id=process_id,
        k=k,
    )

    # 3. Prompt Template
    template = """You are an automotive software expert adhering to ASPICE & AUTOSAR standards.
Answer the user question based strictly on the provided context below.
If the context has no evidence, respond: "The workspace has no relevant information for this question."

Context:
{context}

Question: {question}

Answer:"""
    
    prompt = ChatPromptTemplate.from_template(template)

    chain = (
        {
            "context": (lambda x: x["question"]) | lc_retriever | format_docs,
            "question": lambda x: x["question"],
        }
        | prompt
        | llm
        | StrOutputParser()
    )

    return chain