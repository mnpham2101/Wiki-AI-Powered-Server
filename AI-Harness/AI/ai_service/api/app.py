from fastapi import FastAPI
from ai_service.config import get_settings
from ai_service.logging_setup import setup_logging
from ai_service.api.routes_chat import router as chat_router
from ai_service.api.routes_parse import router as parse_router
from ai_service.api.routes_chunk import router as chunk_router
from ai_service.api.routes_documents import router as documents_router
from ai_service.api.routes_retrieve import router as retrieve_router
from ai_service.api.routes_rag import router as rag_router

def create_app() -> FastAPI:
    s = get_settings()
    setup_logging(s.log_level)
    app = FastAPI(title="AI Harness AI Service")

    @app.get("/ai/health")
    def health():
        return {"status": "ok", "service": "ai", "chat_model": s.chat_model}
    app.include_router(chat_router)
    app.include_router(parse_router)
    app.include_router(chunk_router)
    app.include_router(documents_router)
    app.include_router(retrieve_router)
    app.include_router(rag_router)
    return app

app = create_app()
