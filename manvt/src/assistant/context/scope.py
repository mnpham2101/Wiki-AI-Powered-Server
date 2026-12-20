"""Kiểm tra sớm câu hỏi có thuộc phạm vi AUTOSAR không, để dừng trước khi tốn lần gọi model.

Heuristic theo từ vựng domain: tên module, thuật ngữ glossary và từ khoá mạnh. Các từ quá chung
("bus", "task", "module"...) đứng một mình không đủ để coi là trong phạm vi.
Tên API/ID dạng `<Module>_<Function>` (NvM_ReadAll, Com_SendSignal, SWS_Dem_00123) được tách
theo dấu "_" để nhận ra tên module bên trong (lỗi thật EX09: "NvM_ReadAll" từng bị chặn nhầm).
Giới hạn đã biết: câu hỏi AUTOSAR không chứa từ khoá mạnh nào sẽ bị từ chối nhầm.
"""

from __future__ import annotations

import re

_STRONG = {
    "autosar", "ecu", "bsw", "mcal", "rte", "swc", "flexray", "dtc", "uds", "obd", "arxml",
    "pdu", "i-pdu", "runnable", "chẩn đoán", "diagnostic", "nvram", "isr", "vfb",
    "sender-receiver", "client-server", "classic platform", "adaptive platform", "iso 14229",
    "iso 15765", "iso-tp", "debounce", "freeze frame", "can bus", "can id", "lin bus",
    "cấu hình ecu", "ecu của",
}  # fmt: skip

# Từ quá chung: chỉ tính khi đi cùng một từ khoá mạnh (tránh "xe bus", "task tuần này").
AMBIGUOUS = {
    "signal", "port", "module", "task", "bus", "flash", "frame", "stack", "schedule",
    "session", "config", "cấu hình", "ethernet", "lin", "os", "event", "runnable entity",
}  # fmt: skip

_CAN_RE = re.compile(r"(?<!\w)CAN(?!\w)")  # "CAN" viết hoa, tránh khớp "can you..."


def build_vocabulary(module_names: list[str], glossary_terms: list[str]) -> set[str]:
    words = {w.lower() for w in [*module_names, *glossary_terms]} | _STRONG
    return words - AMBIGUOUS


def _has(term: str, q: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(term)}(?!\w)", q) is not None


def is_in_scope(question: str, vocabulary: set[str]) -> bool:
    """Trong phạm vi nếu có ít nhất một từ khoá mạnh."""
    if _CAN_RE.search(question):
        return True
    q = question.lower()
    # "_" là ký tự \w nên "nvm_readall" không khớp "nvm"; thay bằng dấu cách để tách tên API.
    q_split = q.replace("_", " ")
    return any(_has(term, q) or _has(term, q_split) for term in vocabulary)
