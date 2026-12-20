"""Ghép 5 tầng thành một lượt chat hoàn chỉnh.

Luồng: session -> lọc PII -> kiểm phạm vi -> chọn đường:
  * chain glossary (câu "X là gì?" khớp chính xác glossary), hoặc
  * agent (model <-> tool, có guard, retry, giới hạn lượt gọi)
-> kiểm câu trả lời với dữ liệu tool (sửa tối đa 1 lần) -> ghi metrics.
Toàn bộ lượt chạy dưới một run cha nên LangSmith hiển thị một trace duy nhất.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    ToolRetryMiddleware,
)
from langchain.agents.middleware.model_call_limit import ModelCallLimitExceededError
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda

from assistant.config import Settings
from assistant.context.pii import redact
from assistant.context.prompts import (
    AUTH_ERROR_MESSAGE,
    LIMIT_MESSAGE,
    OUT_OF_SCOPE_MESSAGE,
    REPAIR_PROMPT,
    SYSTEM_ERROR_MESSAGE,
    SYSTEM_PROMPT,
    UNVERIFIED_MESSAGE,
)
from assistant.context.scope import build_vocabulary, is_in_scope
from assistant.context.session import Ctx, UnknownUserError, load_session
from assistant.operations.metrics import TurnMetrics, UsageCallback, append_log
from assistant.orchestration.glossary_chain import build_glossary_chain, match_definition_question
from assistant.tools.autosar_tools import KNOWLEDGE_TOOLS, ToolUnavailableError, build_tools
from assistant.tools.knowledge_base import KnowledgeBase
from assistant.verification.citation_check import ToolEvidence, collect_evidence, verify_answer
from assistant.verification.tool_guard import ToolGuardMiddleware


@dataclass
class TurnResult:
    answer: str
    status: str
    sources: list[str] = field(default_factory=list)
    metrics: TurnMetrics | None = None


class AutosarAssistant:
    def __init__(
        self,
        settings: Settings | None = None,
        model: BaseChatModel | None = None,
        kb: KnowledgeBase | None = None,
        log: bool = True,
    ):
        self.settings = settings or Settings()
        self.kb = kb or KnowledgeBase(self.settings.data_dir)
        self.model = model or init_chat_model(self.settings.model_name, temperature=0)
        self.log = log
        self.vocabulary = build_vocabulary(self.kb.module_names(), list(self.kb.glossary))
        self.glossary_chain = build_glossary_chain(self.model)
        self.agent = create_agent(
            model=self.model,
            tools=build_tools(self.kb),
            system_prompt=SYSTEM_PROMPT,
            context_schema=Ctx,
            middleware=[
                ModelCallLimitMiddleware(
                    run_limit=self.settings.max_model_calls, exit_behavior="error"
                ),
                ModelRetryMiddleware(
                    max_retries=self.settings.max_tool_retries,
                    on_failure="error",
                    initial_delay=self.settings.tool_retry_delay,
                    jitter=False,
                ),
                ToolGuardMiddleware(KNOWLEDGE_TOOLS, self.kb.module_names()),
                ToolRetryMiddleware(
                    max_retries=self.settings.max_tool_retries,
                    retry_on=(ToolUnavailableError,),
                    on_failure="error",
                    initial_delay=self.settings.tool_retry_delay,
                    jitter=False,
                ),
            ],
        )
        self._turn = RunnableLambda(self._run, name="autosar_assistant_turn")

    # ------------------------------------------------------------------ public
    def chat(self, question: str, user_id: str) -> TurnResult:
        run_id = str(uuid.uuid4())
        metrics = TurnMetrics(trace_id=run_id, user_id=user_id)
        usage = UsageCallback()
        cleaned = redact(question)
        metrics.pii_redacted = cleaned.found
        t0 = time.perf_counter()
        try:
            result = self._turn.invoke(
                {"question": cleaned.text, "user_id": user_id, "metrics": metrics},
                config={
                    "run_id": run_id,
                    "callbacks": [usage],
                    "tags": ["week1"],
                    "metadata": {"user_id": user_id},
                },
            )
        except Exception as exc:  # noqa: BLE001 - lưới an toàn cuối: không để lộ traceback ra UI
            metrics.error = f"{type(exc).__name__}: {exc}"
            result = TurnResult(SYSTEM_ERROR_MESSAGE, "system_error")
        metrics.latency_s = time.perf_counter() - t0
        metrics.apply_usage(usage, self.settings.model_name)
        metrics.status = result.status
        result.metrics = metrics
        if self.log:
            append_log(metrics, self.settings.log_dir, cleaned.text)
        return result

    # ----------------------------------------------------------------- private
    def _run(self, inp: dict, config: RunnableConfig) -> TurnResult:
        question: str = inp["question"]
        metrics: TurnMetrics = inp["metrics"]

        # Tầng 1: Context
        try:
            ctx = load_session(inp["user_id"], self.settings.data_dir)
        except UnknownUserError as exc:
            metrics.error = str(exc)
            return TurnResult(AUTH_ERROR_MESSAGE, "auth_error")
        if not is_in_scope(question, self.vocabulary):
            metrics.route = "none"
            return TurnResult(OUT_OF_SCOPE_MESSAGE, "out_of_scope")

        # Chain cho câu định nghĩa đơn giản
        term = match_definition_question(question)
        key = self.kb.find_term_exact(term) if term else None
        if key:
            metrics.route = "chain"
            return self._run_glossary_chain(question, key, config, metrics)

        # Tầng 3: Orchestration bằng agent
        try:
            state = self.agent.invoke(
                {"messages": [HumanMessage(question)]},
                context=ctx,
                config={
                    **config,
                    "metadata": {**config.get("metadata", {}), "team_id": ctx.team_id},
                },
            )
        except ModelCallLimitExceededError:
            return TurnResult(LIMIT_MESSAGE, "limit_exceeded")
        except ToolUnavailableError as exc:
            metrics.error = str(exc)
            return TurnResult(SYSTEM_ERROR_MESSAGE, "system_error")

        messages = state["messages"]
        metrics.count_rejections(messages)
        evidence = collect_evidence(messages)
        answer = _text(messages[-1])
        return self._verify_and_repair(answer, evidence, messages, config, metrics)

    def _run_glossary_chain(
        self, question: str, key: str, config: RunnableConfig, metrics: TurnMetrics
    ) -> TurnResult:
        source = f"GLOSS-{key}"
        definition = self.kb.glossary[key]
        # Cùng nguồn dữ liệu với tool lookup_glossary: ghi lại để metrics/eval thấy nguồn đã dùng.
        metrics.direct_lookups.append("lookup_glossary")
        answer = self.glossary_chain.invoke(
            {"question": question, "source": source, "definition": definition}, config=config
        )
        evidence = ToolEvidence(sources={source}, text=f"{source} {definition}")
        return self._verify_and_repair(
            answer, evidence, [HumanMessage(question)], config, metrics, fallback=definition
        )

    def _verify_and_repair(
        self,
        answer: str,
        evidence: ToolEvidence,
        messages: list,
        config: RunnableConfig,
        metrics: TurnMetrics,
        fallback: str | None = None,
    ) -> TurnResult:
        # Tầng 4: Verification sau trả lời
        check = verify_answer(answer, evidence)
        if not check.ok:
            metrics.verification_problems = check.problems
            metrics.citation_repairs += 1
            repair = REPAIR_PROMPT.format(
                problem=check.problem,
                valid_ids=", ".join(sorted(evidence.sources)) or "(không có)",
            )
            reply = self.model.invoke(
                [SystemMessage(SYSTEM_PROMPT), *messages, HumanMessage(repair)],
                config={**config, "run_name": "answer_repair"},
            )
            answer = _text(reply)
            check = verify_answer(answer, evidence)
        if not check.ok:
            metrics.verification_problems = check.problems
            if fallback:  # chain glossary: trả nguyên văn định nghĩa đã xác minh
                src = next(iter(evidence.sources))
                return TurnResult(f"{fallback} [{src}]", "ok", [src])
            return TurnResult(UNVERIFIED_MESSAGE, "unverified", sorted(evidence.sources))
        return TurnResult(answer, "ok", check.cited)


def _text(message) -> str:
    content = getattr(message, "content", "")
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return str(content)
