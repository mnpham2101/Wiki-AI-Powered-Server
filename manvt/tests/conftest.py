import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from assistant.config import Settings
from assistant.tools.knowledge_base import KnowledgeBase


@pytest.fixture
def settings(tmp_path) -> Settings:
    return replace(
        Settings(),
        data_dir=ROOT / "data",
        log_dir=tmp_path / "logs",
        tool_retry_delay=0.0,
        max_model_calls=5,
        max_tool_retries=2,
    )


@pytest.fixture
def kb(settings) -> KnowledgeBase:
    return KnowledgeBase(settings.data_dir)


def pytest_collection_modifyitems(config, items):
    if os.getenv("OPENAI_API_KEY"):
        return
    skip = pytest.mark.skip(reason="cần OPENAI_API_KEY để gọi model thật")
    for item in items:
        if "llm" in item.keywords:
            item.add_marker(skip)
