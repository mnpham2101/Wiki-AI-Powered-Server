"""Kiểm tra đề xuất tool của model TRƯỚC khi harness thực thi.

Không hợp lệ -> không chạy tool, trả ToolMessage lỗi để model đề xuất lại.
"""

from __future__ import annotations

from collections.abc import Callable

from langchain.agents.middleware import AgentMiddleware, ToolCallRequest
from langchain_core.messages import ToolMessage

REJECT_PREFIX = "VERIFICATION_REJECTED"
IDENTITY_KEYS = {"userid", "teamid", "employeeid", "team", "user", "username", "teamname"}
MAX_TEXT_ARG = 300


class ToolGuardMiddleware(AgentMiddleware):
    def __init__(self, allowed_tools: set[str], module_allowlist: list[str]):
        super().__init__()
        self.allowed_tools = allowed_tools
        self.modules = {m.lower() for m in module_allowlist}

    def validate(self, name: str, args: dict) -> str | None:
        """Trả về lý do từ chối, hoặc None nếu hợp lệ."""
        if name not in self.allowed_tools:
            return f"tool '{name}' không nằm trong allowlist"
        if IDENTITY_KEYS & {k.lower().replace("_", "").replace("-", "") for k in args}:
            return "không được truyền tham số danh tính; danh tính lấy từ phiên đăng nhập"
        for key in ("query", "term"):
            if key in args:
                val = args[key]
                if not isinstance(val, str) or not val.strip():
                    return f"'{key}' phải là chuỗi không rỗng"
                if len(val) > MAX_TEXT_ARG:
                    return f"'{key}' dài quá {MAX_TEXT_ARG} ký tự"
        module = args.get("module")
        if name == "get_module_info" and module is None:
            return "thiếu tham số 'module'"
        if module is not None and (
            not isinstance(module, str) or module.lower() not in self.modules
        ):
            return f"module '{module}' không thuộc allowlist {sorted(self.modules)}"
        return None

    def wrap_tool_call(
        self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], ToolMessage]
    ) -> ToolMessage:
        call = request.tool_call
        reason = self.validate(call["name"], call.get("args") or {})
        if reason:
            return ToolMessage(
                content=f"{REJECT_PREFIX}: {reason}. Hãy đề xuất lại tool call hợp lệ.",
                tool_call_id=call["id"],
                name=call["name"],
                status="error",
            )
        return handler(request)
