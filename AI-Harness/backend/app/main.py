from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.db import connect, init_db
from app.errors import register_error_handlers
from app.logging_setup import setup_logging

def create_app() -> FastAPI:
    environmentSettings = get_settings()
    setup_logging(environmentSettings.log_level)
    app = FastAPI(title="AI Harness Backend")
    app.add_middleware(
        CORSMiddleware, 
        allow_origins=environmentSettings.cors_origins, 
        allow_methods=["*"],        # Allow all HTTP methods (GET, POST, PUT, DELETE, etc.)
        allow_headers=["*"])
    app.state.db = connect(environmentSettings.sqlite_path)
    init_db(
        app.state.db, 
        environmentSettings.seed_admin_id,          # admin account for sqlite db
        environmentSettings.knowledge_root)
    app.state.settings = environmentSettings
    register_error_handlers(app)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "service": "backend"}
    return app

app = create_app()