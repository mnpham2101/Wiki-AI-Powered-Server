from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.db import connect, init_db
from app.errors import register_error_handlers
from app.logging_setup import setup_logging
from app.files.routes import router as files_router
from app.curation.routes import router as curation_router
from app.users.routes import router as users_router
from app.ai_proxy.routes_chat import router as chat_proxy_router
from app.ai_proxy.routes_ask import router as ask_router
from app.ai_proxy.routes_embedding import router as embedding_proxy_router
from app.users.seed import seed_default_users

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
    seed_default_users(app.state.db, environmentSettings.knowledge_root, environmentSettings.seed_admin_id)
    app.state.settings = environmentSettings
    register_error_handlers(app)
    app.include_router(users_router)
    app.include_router(files_router)
    app.include_router(curation_router)
    app.include_router(chat_proxy_router)
    app.include_router(ask_router)
    app.include_router(embedding_proxy_router)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "service": "backend"}
    return app

app = create_app()