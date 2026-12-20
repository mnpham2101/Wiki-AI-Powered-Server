"""Fake chat model trả lời theo kịch bản, để test harness không cần gọi OpenAI."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

Step = AIMessage | Callable[[list[BaseMessage]], AIMessage]


def ai(content: str = "", tool_calls: list[dict] | None = None, tokens=(500, 50)) -> AIMessage:
    calls = [
        {
            "name": c["name"],
            "args": c.get("args", {}),
            "id": c.get("id", f"call_{i}"),
            "type": "tool_call",
        }
        for i, c in enumerate(tool_calls or [])
    ]
    return AIMessage(
        content=content,
        tool_calls=calls,
        usage_metadata={
            "input_tokens": tokens[0],
            "output_tokens": tokens[1],
            "total_tokens": tokens[0] + tokens[1],
        },
    )


class ScriptedChatModel(BaseChatModel):
    steps: list[Any]
    seen: list[list[BaseMessage]] = Field(default_factory=list)
    index: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.seen.append(list(messages))
        step = self.steps[min(self.index, len(self.steps) - 1)]
        self.index += 1
        msg = step(messages) if callable(step) else step.model_copy(deep=True)
        return ChatResult(generations=[ChatGeneration(message=msg)])
