"""LangChain Adapter: Wraps your existing HybridRetriever as a LangChain BaseRetriever."""
from __future__ import annotations

from typing import Any, List
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever

from app.rag.retriever import HybridRetriever


class LangChainHybridRetriever(BaseRetriever):
    """Adapter biến HybridRetriever thành LangChain Retriever chuẩn."""
    retriever: Any
    workspace_id: str
    process_id: str = ""
    k: int = 8

    class Config:
        arbitrary_types_allowed = True

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun | None = None
    ) -> List[Document]:
        filters = {"process_id": self.process_id} if self.process_id else None
        
        # Gọi chính bộ HybridRetriever của bạn
        scored_chunks = self.retriever.retrieve(
            workspace_id=self.workspace_id,
            query=query,
            k=self.k,
            filters=filters,
        )

        docs = []
        for sc in scored_chunks:
            doc = Document(
                page_content=sc.chunk.text,
                metadata={
                    "source": sc.chunk.source_filename or sc.chunk.document_title,
                    "heading_path": " > ".join(sc.chunk.heading_path),
                    "chunk_id": sc.chunk.chunk_id,
                    "score": sc.score,
                },
            )
            docs.append(doc)
        return docs