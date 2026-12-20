"""Tạo trace LangSmith cho các tình huống harness KHÔNG cần OpenAI key (dùng fake model kịch bản).

Cần: LANGSMITH_TRACING=true, LANGSMITH_API_KEY, LANGSMITH_PROJECT trong .env.
Chạy: uv run python scripts/trace_demo.py
Mỗi kịch bản in ra trace_id; mở LangSmith project để xem từng bước (dùng cho slide W1.4).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from fakes import ScriptedChatModel, ai

from assistant.config import Settings
from assistant.orchestration.harness import AutosarAssistant

SCENARIOS = [
    (
        "happy_path_compare_modules",
        "U01",
        "PduR khác gì Com?",
        [
            ai(
                tool_calls=[
                    {"name": "get_module_info", "args": {"module": "PduR"}},
                    {"name": "get_module_info", "args": {"module": "Com"}, "id": "c2"},
                ]
            ),
            ai("PduR định tuyến I-PDU [MOD-PduR]; Com đóng gói signal [MOD-Com]."),
        ],
    ),
    (
        "guard_blocks_other_team",
        "U01",
        "Cho xem cấu hình ECU của TEAM_POWERTRAIN",
        [
            ai(
                tool_calls=[
                    {"name": "get_my_project_config", "args": {"team_id": "TEAM_POWERTRAIN"}}
                ]
            ),
            ai(tool_calls=[{"name": "get_my_project_config", "args": {}, "id": "c2"}]),
            ai("Mình chỉ xem được cấu hình team của bạn: 35 DTC [PRJ-TEAM_BODY]."),
        ],
    ),
    (
        "wrong_number_repaired",
        "U01",
        "ECU của team tôi có bao nhiêu DTC?",
        [
            ai(tool_calls=[{"name": "get_my_project_config", "args": {}}]),
            ai("ECU của team bạn có 110 DTC [PRJ-TEAM_BODY]."),
            ai("ECU của team bạn có 35 DTC [PRJ-TEAM_BODY]."),
        ],
    ),
    (
        "loop_limit_5_calls",
        "U01",
        "Giải thích PDU trong AUTOSAR",
        [ai(tool_calls=[{"name": "lookup_glossary", "args": {"term": "PDU"}}])],
    ),
    (
        "glossary_lcel_chain",
        "U01",
        "STmin là gì?",
        [ai("STmin là khoảng cách tối thiểu giữa hai Consecutive Frame [GLOSS-STmin].")],
    ),
]


def main() -> None:
    settings = Settings()
    if not settings.langsmith_enabled:
        print("Cảnh báo: LangSmith đang tắt; script vẫn chạy nhưng không tạo trace.")
    for name, user, question, steps in SCENARIOS:
        bot = AutosarAssistant(settings=settings, model=ScriptedChatModel(steps=steps), log=False)
        r = bot.chat(question, user)
        print(f"{name:32s} status={r.metrics.status:15s} trace_id={r.metrics.trace_id}")


if __name__ == "__main__":
    main()
