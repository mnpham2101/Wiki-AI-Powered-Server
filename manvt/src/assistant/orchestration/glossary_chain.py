"""Chain LCEL cho câu hỏi định nghĩa đơn giản ("X là gì?") khi X khớp chính xác glossary.

Thứ tự xử lý đã biết trước (tra glossary bằng code -> 1 lần gọi model để diễn đạt), nên dùng
chain thay vì agent: 1 model call thay vì 2, không cần tool-calling.
"""

from __future__ import annotations

import re

from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable

_DEFINITION_Q = re.compile(
    r"^\s*(?:(?:cho (?:mình|tôi|em) hỏi|định nghĩa)\s*:?\s*)?(?P<term>[\w\-\s/]{1,40}?)\s+"
    r"(?:là gì|nghĩa là gì|là cái gì)\s*\??\s*$|^\s*what\s+is\s+(?:an?\s+)?(?P<en>[\w\-\s/]{1,40}?)\s*\??\s*$",
    re.IGNORECASE,
)

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            (
                "Bạn là AUTOSAR Assistant. Diễn đạt lại định nghĩa được cung cấp bằng tiếng Việt, "
                "1-3 câu, không thêm thông tin ngoài định nghĩa. Kết thúc bằng nguồn [{source}]."
            ),
        ),
        ("human", "Câu hỏi: {question}\nĐịnh nghĩa nguồn [{source}]: {definition}"),
    ]
)


def match_definition_question(question: str) -> str | None:
    m = _DEFINITION_Q.match(question)
    if not m:
        return None
    return (m.group("term") or m.group("en") or "").strip() or None


def build_glossary_chain(model: BaseChatModel) -> Runnable:
    # LCEL: prompt | model | parser. Chỉ bước model tiêu thụ token.
    return (PROMPT | model | StrOutputParser()).with_config(run_name="glossary_chain")
