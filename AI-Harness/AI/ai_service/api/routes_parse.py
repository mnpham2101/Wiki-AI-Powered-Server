"""Expose document parsing to internal AI service callers."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ai_service.config import HARNESS_ROOT
from ai_service.parsers import FetchError, ParseError, UnsupportedFormatError, is_url, parse


router = APIRouter(prefix="/ai", tags=["parsers"])
ALLOWED_ROOT = HARNESS_ROOT.parent


class ParseRequest(BaseModel):
    path: str | None = None
    url: str | None = None


class ParsedDocument(BaseModel):
    page_content: str
    metadata: dict[str, str | int]


class ParseResponse(BaseModel):
    documents: list[ParsedDocument]


def _resolve_inside_root(raw: str) -> Path:
    root = ALLOWED_ROOT.resolve()
    try:
        candidate = root / raw
        if Path(candidate.anchor) != Path(root.anchor):
            raise HTTPException(status_code=403, detail="path is outside the allowed root")
        path = candidate.resolve()
    except (OSError, ValueError, RuntimeError) as exc:
        raise ParseError("could not resolve document path") from exc
    if not path.is_relative_to(root):
        raise HTTPException(status_code=403, detail="path is outside the allowed root")
    return path


@router.post("/parse", response_model=ParseResponse)
def parse_document(request: ParseRequest) -> ParseResponse:
    if (request.path is None) == (request.url is None):
        raise HTTPException(status_code=400, detail="send exactly one of 'path' or 'url'")

    try:
        if request.url is not None:
            url = request.url.strip()
            if not is_url(url):
                raise HTTPException(status_code=400, detail="url must start with http:// or https://")
            try:
                docs = parse(url)
            except FetchError:
                raise
            except ParseError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        else:
            if not request.path or not request.path.strip():
                raise HTTPException(status_code=400, detail="path must not be blank")
            docs = parse(_resolve_inside_root(request.path))
    except UnsupportedFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except FetchError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return ParseResponse(documents=[
        ParsedDocument(page_content=doc.page_content, metadata=doc.metadata) for doc in docs
    ])
