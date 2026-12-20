"""Định nghĩa tool. Model chỉ nhìn tên, schema và docstring, nên docstring phải rõ và khác biệt.

Mỗi kết quả trả về kèm `sources` (id nguồn) để tầng verification kiểm tra trích dẫn.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any

from langchain.tools import ToolRuntime, tool

from assistant.context.session import Ctx
from assistant.tools.knowledge_base import KnowledgeBase


class ToolUnavailableError(Exception):
    """Kho tri thức hoặc hệ thống ngoài không phản hồi."""


def _unavailable_on_error(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Mọi lỗi hạ tầng (file, I/O, dữ liệu hỏng) quy về ToolUnavailableError để retry rồi dừng."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except ToolUnavailableError:
            raise
        except Exception as exc:
            raise ToolUnavailableError(f"{fn.__name__}: {type(exc).__name__}: {exc}") from exc

    return wrapper


def build_tools(kb: KnowledgeBase) -> list:
    @tool
    @_unavailable_on_error
    def search_autosar_spec(query: str, module: str | None = None) -> dict:
        """Tìm đoạn tóm tắt spec AUTOSAR Classic Platform liên quan đến câu hỏi (văn bản mô tả hành vi, cơ chế, luồng xử lý).

        Dùng khi cần giải thích CÁCH một cơ chế hoạt động (ví dụ debounce của Dem, transmission
        mode của Com, luồng gửi signal). Không dùng để tra định nghĩa ngắn (dùng lookup_glossary)
        hay bảng thông tin tổng quan của một module (dùng get_module_info).

        Args:
            query: Câu truy vấn ngắn bằng từ khoá, tiếng Việt hoặc tiếng Anh.
            module: Tuỳ chọn, giới hạn trong một module (Com, PduR, CanIf, CanTp, Dcm, Dem, NvM, Os, RTE).

        Returns:
            Danh sách đoạn spec (id, tài liệu, section, nội dung) và `sources` để trích dẫn.
        """
        hits = kb.search(query, module=module)
        return {
            "results": [
                {k: h[k] for k in ("id", "doc", "release", "section", "title", "text")}
                for h in hits
            ],
            "sources": [h["id"] for h in hits],
        }

    @tool
    @_unavailable_on_error
    def get_module_info(module: str) -> dict:
        """Lấy thông tin tổng quan có cấu trúc của MỘT module BSW: tên đầy đủ, layer, vai trò, module tầng trên/dưới, API chính, tài liệu spec.

        Dùng khi người dùng hỏi một module là gì, nằm ở đâu, giao tiếp với module nào, hoặc so
        sánh hai module (gọi một lần cho mỗi module).

        Args:
            module: Tên module, một trong: Com, PduR, CanIf, CanTp, Dcm, Dem, NvM, Os, RTE.

        Returns:
            Thông tin module và `sources` dạng MOD-<tên>.
        """
        key = kb.find_module(module)
        if key is None:
            return {"error": f"Không có module '{module}' trong kho tri thức.", "sources": []}
        return {"module": key, **kb.modules[key], "sources": [f"MOD-{key}"]}

    @tool
    @_unavailable_on_error
    def lookup_glossary(term: str) -> dict:
        """Tra định nghĩa ngắn của một thuật ngữ hoặc từ viết tắt AUTOSAR (ví dụ I-PDU, SWC, DTC, STmin, HRH).

        Dùng khi người dùng hỏi "X là gì" với một thuật ngữ đơn lẻ. Không dùng cho cơ chế phức tạp.

        Args:
            term: Thuật ngữ hoặc từ viết tắt.

        Returns:
            Định nghĩa và `sources` dạng GLOSS-<thuật ngữ>.
        """
        key = kb.find_term(term)
        if key is None:
            return {"error": f"Chưa có thuật ngữ '{term}' trong glossary.", "sources": []}
        return {"term": key, "definition": kb.glossary[key], "sources": [f"GLOSS-{key}"]}

    @tool
    @_unavailable_on_error
    def get_my_project_config(runtime: ToolRuntime[Ctx]) -> dict:
        """Lấy tóm tắt cấu hình ECU (số CAN controller, số PDU, số DTC, block NvM, scalability class OS...) của team của NGƯỜI ĐANG ĐĂNG NHẬP.

        Không cần tham số: team được xác định từ phiên đăng nhập. Tool này không thể đọc cấu
        hình của team khác.

        Returns:
            Cấu hình ECU của team và `sources` dạng PRJ-<team>.
        """
        team_id = runtime.context.team_id  # Danh tính từ session, model không điền được
        cfg = kb.project_config(team_id)
        if cfg is None:
            return {"error": "Team của bạn chưa có cấu hình ECU trong hệ thống.", "sources": []}
        return {"config": cfg, "sources": [f"PRJ-{team_id}"]}

    return [search_autosar_spec, get_module_info, lookup_glossary, get_my_project_config]


KNOWLEDGE_TOOLS = {
    "search_autosar_spec",
    "get_module_info",
    "lookup_glossary",
    "get_my_project_config",
}
