import pytest
from harness import Harness, build_harness

@pytest.fixture
def harness(tmp_path, monkeypatch) -> Harness:
    return build_harness(tmp_path, monkeypatch, live=False)

@pytest.fixture
def live_harness(tmp_path, monkeypatch) -> Harness:
    from ai_service.config import get_settings          # loads AI-Harness/.env
    s = get_settings()
    missing = [name for name, value in (("LLM_BASE_URL", s.llm_base_url), ("LLM_API_KEY", s.llm_api_key),
                                        ("EMBEDDING_API_KEY", s.embedding_api_key)) if not value]
    if missing:
        pytest.skip(f"live tests need {', '.join(missing)} (see TASK-M1-P0-07)")
    return build_harness(tmp_path, monkeypatch, live=True)
