"""One error contract: {"error": {"code": ..., "message": ...}} (TASK-303).

Internal details (stack traces, paths, provider messages) are logged, never
returned.
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.ingestion import IngestionError

from .ports import LLMError

log = logging.getLogger(__name__)


class ApiError(Exception):
    """An expected failure with the HTTP status and machine code to report."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'][1:]) or e['loc'][0]}: {e['msg']}" for e in exc.errors()
        )
        return error_response(422, "validation_error", problems or "Invalid request.")

    @app.exception_handler(HTTPException)
    async def _http(request: Request, exc: HTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return error_response(exc.status_code, code, str(exc.detail))

    @app.exception_handler(IngestionError)
    async def _ingestion(request: Request, exc: IngestionError) -> JSONResponse:
        return error_response(422, "ingestion_failed", str(exc))

    @app.exception_handler(LLMError)
    async def _llm(request: Request, exc: LLMError) -> JSONResponse:
        log.error("LLM failure: %s", exc)
        return error_response(502, "llm_error", "The language model service failed; try again later.")

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        if exc.__class__.__name__ == "EmbeddingError":
            log.error("Embedding failure: %s", exc)
            return error_response(503, "embedding_failed", str(exc) or "The embedding service failed; check the OpenAI API key and try again.")
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return error_response(500, "internal_error", "Internal server error.")
