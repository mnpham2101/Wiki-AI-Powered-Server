"""Chỉ số vận hành của một lượt chat. Ghi log JSONL để tổng hợp bảng cost.

Token và số lần gọi model/tool được đếm bằng callback trên MỌI lần gọi trong lượt, nên các lượt
dừng giữa chừng (vượt giới hạn, lỗi hệ thống) vẫn được tính đủ chi phí.
"""

from __future__ import annotations

import json
import warnings
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import BaseMessage, ToolMessage
from langchain_core.outputs import LLMResult

from assistant.operations.cost import PRICES_PER_1M, cost_usd, model_key
from assistant.verification.tool_guard import REJECT_PREFIX


class UsageCallback(BaseCallbackHandler):
    """Đếm model call, token, tool call thật sự chạy trong một lượt."""

    def __init__(self) -> None:
        self.model_calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.tools_used: list[str] = []

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        self.model_calls += 1
        for gens in response.generations:
            for g in gens:
                usage = getattr(getattr(g, "message", None), "usage_metadata", None) or {}
                self.input_tokens += usage.get("input_tokens", 0)
                self.output_tokens += usage.get("output_tokens", 0)

    def on_tool_start(self, serialized: dict[str, Any], input_str: str, **kwargs: Any) -> None:
        name = (serialized or {}).get("name") or kwargs.get("name") or "unknown"
        self.tools_used.append(name)


@dataclass
class TurnMetrics:
    trace_id: str
    user_id: str
    status: str = "ok"
    route: str = "agent"
    model_calls: int = 0
    tool_calls: int = 0
    tools_used: list[str] = field(default_factory=list)
    # Nguồn tri thức harness tự tra (không qua tool call của model), vd. route chain đọc glossary.
    direct_lookups: list[str] = field(default_factory=list)
    rejected_tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    cost_usd: float = 0.0
    pii_redacted: list[str] = field(default_factory=list)
    citation_repairs: int = 0
    verification_problems: list[str] = field(default_factory=list)
    error: str | None = None
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def apply_usage(self, usage: UsageCallback, model_name: str) -> None:
        self.model_calls = usage.model_calls
        self.input_tokens = usage.input_tokens
        self.output_tokens = usage.output_tokens
        self.tools_used = [*usage.tools_used, *self.direct_lookups]
        self.tool_calls = len(usage.tools_used)  # chỉ đếm tool call model đề xuất
        if model_key(model_name) not in PRICES_PER_1M:
            warnings.warn(
                f"Chưa có giá cho model {model_name} trong operations/cost.py, cost ghi 0",
                stacklevel=2,
            )
        self.cost_usd = cost_usd(model_name, self.input_tokens, self.output_tokens)

    def count_rejections(self, messages: list[BaseMessage]) -> None:
        self.rejected_tool_calls = sum(
            1
            for m in messages
            if isinstance(m, ToolMessage)
            and isinstance(m.content, str)
            and m.content.startswith(REJECT_PREFIX)
        )

    def to_dict(self) -> dict:
        return asdict(self)

    def summary(self) -> str:
        return (
            f"trace_id={self.trace_id[:8]} status={self.status} route={self.route} "
            f"model_calls={self.model_calls} tool_calls={self.tool_calls} "
            f"tokens={self.input_tokens}+{self.output_tokens} "
            f"latency={self.latency_s:.2f}s cost=${self.cost_usd:.6f}"
        )


def append_log(metrics: TurnMetrics, log_dir: Path, question: str) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    record = {**metrics.to_dict(), "question": question}
    with (log_dir / "turns.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
