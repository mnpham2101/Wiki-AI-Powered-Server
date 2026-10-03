"""MCP-compatible endpoint exposing workspace, query and upload tools."""
from __future__ import annotations

import base64
import json
from io import BytesIO
from typing import Any

from fastapi import APIRouter, Request

from . import storage
from .routes_files import check_ids
from .schemas import QueryRequest

router = APIRouter()


def _tool_schema(name: str, description: str, properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required or list(properties.keys()),
            "additionalProperties": False,
        },
    }


def _workspace_summary(deps: Any, workspace_id: str) -> dict[str, Any]:
    files = storage.list_files(deps.settings, workspace_id)
    process_ids = sorted({f.get("process_id", "") for f in files if f.get("process_id")})
    return {
        "workspace_id": workspace_id,
        "file_count": len(files),
        "process_ids": process_ids,
        "files": files,
    }


@router.post("/api/mcp")
async def mcp_endpoint(request: Request) -> dict[str, Any]:
    body = await request.json()
    method = body.get("method")
    req_id = body.get("id")
    deps = request.app.state.deps

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "autosar-rag-mcp", "version": "1.0.0"},
            },
        }

    if method == "tools/list":
        tools = [
            _tool_schema(
                "workspace_search",
                "Search the indexed workspace for evidence related to a question.",
                {
                    "workspace_id": {"type": "string", "description": "Workspace identifier."},
                    "question": {"type": "string", "description": "Question to answer."},
                    "process_id": {"type": "string", "description": "Optional ASPICE filter, e.g. SWE.1."},
                    "k": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
                    "mode": {"type": "string", "enum": ["general", "traceability", "consistency", "verifiability"], "default": "general"},
                },
                ["workspace_id", "question"],
            ),
            _tool_schema(
                "query_workspace",
                "Run a grounded retrieval-and-answer workflow against a workspace.",
                {
                    "workspace_id": {"type": "string", "description": "Workspace identifier."},
                    "question": {"type": "string", "description": "Question to answer."},
                    "process_id": {"type": "string", "description": "Optional ASN/ASPICE filter, e.g. SWE.1."},
                    "k": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
                    "mode": {"type": "string", "enum": ["general", "traceability", "consistency", "verifiability"], "default": "general"},
                },
                ["workspace_id", "question"],
            ),
            _tool_schema(
                "upload_document",
                "Upload a document to a workspace and ingest it into the review pipeline.",
                {
                    "workspace_id": {"type": "string", "description": "Target workspace."},
                    "process_id": {"type": "string", "description": "Optional ASPICE process ID."},
                    "file_name": {"type": "string", "description": "File name as it should appear in the workspace."},
                    "content_base64": {"type": "string", "description": "Base64-encoded file content."},
                    "mime_type": {"type": "string", "description": "Optional MIME type."},
                },
                ["workspace_id", "file_name", "content_base64"],
            ),
            _tool_schema(
                "list_workspaces",
                "List all workspaces and their metadata.",
                {},
                [],
            ),
            _tool_schema(
                "get_workspace_data",
                "Return the workspace metadata and file records for a given workspace.",
                {"workspace_id": {"type": "string", "description": "Workspace to inspect."}},
                ["workspace_id"],
            ),
            _tool_schema(
                "health_check",
                "Return health information for the backend, LLM provider and vector store.",
                {},
                [],
            ),
        ]
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}}

    if method == "tools/call":
        params = body.get("params", {})
        tool_name = params.get("name")
        args = params.get("arguments", {})

        if tool_name == "health_check":
            result = {
                "status": "ok",
                "provider": getattr(deps.settings, "provider", "offline"),
                "llm_configured": deps.llm is not None,
                "vector_store_ok": True,
            }
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}}

        if tool_name == "list_workspaces":
            workspaces = storage.list_workspaces(deps.settings)
            result = [{"workspace_id": ws, "files": storage.list_files(deps.settings, ws)} for ws in workspaces]
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}], "structuredContent": {"workspaces": result}}}

        if tool_name == "get_workspace_data":
            workspace_id = args.get("workspace_id", "")
            check_ids(workspace_id)
            result = _workspace_summary(deps, workspace_id)
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}], "structuredContent": result}}

        if tool_name == "upload_document":
            workspace_id = args.get("workspace_id", "")
            process_id = args.get("process_id", "")
            file_name = args.get("file_name")
            content_b64 = args.get("content_base64")
            if not file_name or not content_b64:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "file_name and content_base64 are required"}}
            process_id = check_ids(workspace_id, process_id)
            raw = base64.b64decode(content_b64)
            if deps.ingestor is None:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32002, "message": "ingestor_not_configured"}}
            file_id, path, size = storage.save_upload(BytesIO(raw), deps.settings, workspace_id, file_name)
            try:
                result = deps.ingestor.ingest(path, workspace_id, process_id)
            except Exception as exc:  # pragma: no cover - tool path keeps behavior simple
                path.unlink(missing_ok=True)
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32003, "message": str(exc)}}
            payload = {
                "file_id": file_id,
                "workspace_id": workspace_id,
                "process_id": process_id,
                "original_filename": file_name,
                "document_id": result.document_id,
                "chunk_count": len(result.chunks),
                "counts_by_type": result.counts_by_type,
                "warnings": result.warnings,
            }
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "structuredContent": payload}}

        if tool_name in {"query_workspace", "workspace_search"}:
            workspace_id = args.get("workspace_id", "")
            question = args.get("question", "")
            if not workspace_id or not question:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "workspace_id and question are required"}}
            process_id = args.get("process_id") or ""
            mode = args.get("mode", "general")
            k = int(args.get("k", deps.settings.default_k))
            qreq = QueryRequest(workspace_id=workspace_id, question=question, process_id=process_id, mode=mode, k=k)
            if deps.llm is None or deps.retriever is None or deps.renderer is None:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32002, "message": "retrieval_or_llm_not_configured"}}
            from .routes_query import query as query_route

            class _FakeApp:
                state = type("State", (), {"deps": deps})()

            response = query_route(type("Req", (), {"app": _FakeApp()})(), qreq)
            payload = {
                "answer": response.answer,
                "grounded": response.grounded,
                "evidence_count": response.evidence_count,
                "citation_valid": response.citation_valid,
                "citation_issues": response.citation_issues,
                "sources": [s.model_dump() for s in response.sources],
            }
            return {"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "structuredContent": payload}}

        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"tool not found: {tool_name}"}}

    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"method not found: {method}"}}
