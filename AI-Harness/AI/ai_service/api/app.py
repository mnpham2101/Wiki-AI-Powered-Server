from fastapi import FastAPI
from ai_service.config import get_settings
from ai_service.logging_setup import setup_logging

def create_app() -> FastAPI:
    s = get_settings()
    setup_logging(s.log_level)
    app = FastAPI(title="AI Harness AI Service")

    @app.get("/ai/health")
    def health():
        return {"status": "ok", "service": "ai", "chat_model": s.chat_model}
    return app

app = create_app()