"""App factory (TASK-303): tests and production differ only in the deps passed."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.routes import router as agent_runs_router
from app.review.routes import router as document_reviews_router

from . import routes_chat_memory, routes_files, routes_health, routes_langchain, routes_mcp, routes_query, routes_sessions, routes_stream, routes_workspaces
from .defaults import build_default_deps
from .deps import Deps
from .errors import register_error_handlers


def create_app(deps: Deps | None = None) -> FastAPI:
    deps = deps or build_default_deps()
    app = FastAPI(title="AUTOSAR Wiki API")
    app.state.deps = deps
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(deps.settings.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(routes_health.router)
    app.include_router(routes_files.router)
    app.include_router(routes_query.router)
    app.include_router(routes_stream.router)
    app.include_router(routes_mcp.router)
    app.include_router(routes_workspaces.router)
    app.include_router(routes_chat_memory.router)
    app.include_router(routes_sessions.router)
    app.include_router(routes_langchain.router)
    app.include_router(agent_runs_router)
    app.include_router(document_reviews_router)
    return app
