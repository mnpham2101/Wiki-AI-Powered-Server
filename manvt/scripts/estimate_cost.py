"""Ước tính token và chi phí mỗi kịch bản TRƯỚC khi có số đo thật.

Đếm token bằng tiktoken (o200k_base, tokenizer của gpt-4o-mini) cho system prompt, schema tool,
câu hỏi và kết quả tool thật từ kho tri thức. Output token là giả định (ghi rõ trong bảng).
Khi đã có OpenAI key, dùng scripts/summarize_logs.py để lấy số đo thật từ logs/turns.jsonl.

Chạy: uv run python scripts/estimate_cost.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import tiktoken
from langchain_core.utils.function_calling import convert_to_openai_tool

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assistant.context.prompts import SYSTEM_PROMPT
from assistant.context.session import Ctx
from assistant.operations.cost import cost_usd
from assistant.tools.autosar_tools import build_tools
from assistant.tools.knowledge_base import KnowledgeBase

MODEL = "openai:gpt-4o-mini"
try:
    enc = tiktoken.get_encoding("o200k_base")
    TOKENIZER = "tiktoken o200k_base"
except Exception:  # noqa: BLE001 - không tải được file tokenizer (mạng bị chặn)
    enc = None
    TOKENIZER = "xấp xỉ 1 token / 3 ký tự (không tải được tiktoken)"


def n(text: str) -> int:
    return len(enc.encode(text)) if enc else max(1, round(len(text) / 3))


kb = KnowledgeBase(ROOT / "data")
tools = {t.name: t for t in build_tools(kb)}
schemas = json.dumps([convert_to_openai_tool(t) for t in tools.values()], ensure_ascii=False)
BASE = n(SYSTEM_PROMPT) + n(schemas) + 12  # 12 token overhead định dạng message


class _RT:
    context = Ctx("U01", "TEAM_BODY")


def tool_result(name: str, args: dict) -> str:
    t = tools[name]
    out = t.func(runtime=_RT(), **args) if name == "get_my_project_config" else t.invoke(args)
    return json.dumps(out, ensure_ascii=False)


SCENARIOS = [
    # (tên, câu hỏi, [(tool, args)], output token giả định của câu trả lời, tỉ lệ lưu lượng)
    ("Glossary qua chain LCEL", "STmin là gì?", "chain", 80, 0.35),
    (
        "So sánh module (2 tool)",
        "PduR khác gì Com?",
        [("get_module_info", {"module": "PduR"}), ("get_module_info", {"module": "Com"})],
        250,
        0.25,
    ),
    (
        "Tra spec có trích dẫn",
        "Dem lưu DTC vào NvM như thế nào?",
        [("search_autosar_spec", {"query": "Dem lưu DTC NvM", "module": "Dem"})],
        220,
        0.30,
    ),
    (
        "Cấu hình ECU của team",
        "ECU của team tôi có bao nhiêu DTC?",
        [("get_my_project_config", {})],
        60,
        0.10,
    ),
]
TOOL_CALL_OUT = 25  # token output cho mỗi đề xuất tool_call


def estimate_chain(question: str, answer_out: int) -> tuple[int, int, int]:
    from assistant.orchestration.glossary_chain import PROMPT

    key = kb.find_term_exact("STmin")
    msgs = PROMPT.format_messages(
        question=question, source=f"GLOSS-{key}", definition=kb.glossary[key]
    )
    return sum(n(m.content) for m in msgs) + 8, answer_out, 1


def estimate(question: str, calls, answer_out: int) -> tuple[int, int, int]:
    if calls == "chain":
        return estimate_chain(question, answer_out)
    call1_in = BASE + n(question)
    call1_out = TOOL_CALL_OUT * len(calls)
    results = sum(n(tool_result(name, args)) for name, args in calls)
    call2_in = call1_in + call1_out + results + 8 * len(calls)
    return call1_in + call2_in, call1_out + answer_out, 2


def main() -> None:
    print(f"Tokenizer: {TOKENIZER}")
    print(f"Base context (system prompt + 4 tool schema): {BASE} token\n")
    print(
        "| Kịch bản | Model calls | Tool calls | Input token | Output token | Cost/lượt (USD) | Tỉ lệ |"
    )
    print("|---|---|---|---|---|---|---|")
    blended = 0.0
    for name, q, calls, out, share in SCENARIOS:
        tin, tout, mc = estimate(q, calls, out)
        c = cost_usd(MODEL, tin, tout)
        blended += c * share
        n_tools = 0 if calls == "chain" else len(calls)
        print(f"| {name} | {mc} | {n_tools} | {tin:,} | {tout:,} | {c:.6f} | {share:.0%} |")
    print(f"\nCost trung bình có trọng số: ${blended:.6f}/lượt")
    for per_day in (1_000, 10_000):
        print(
            f"- {per_day:,} lượt/ngày: ${blended * per_day:.2f}/ngày, ${blended * per_day * 30:.2f}/tháng"
        )


if __name__ == "__main__":
    main()
