import dataclasses

import openai
import pytest

from ai_service.config import get_settings
from ai_service.llm.client import chat_completion, check_connection, check_embeddings, error_code, reset_verified
from ai_service.llm.fakes import (FakeOpenAIClient, make_auth_error, make_connection_error,
                          make_permission_error, make_rate_limit_error)

MSGS = [{"role": "user", "content": "hi"}]


@pytest.fixture(autouse=True)
def _fresh_verified_state():
    reset_verified()
    yield
    reset_verified()


S = dataclasses.replace(get_settings(), chat_model="gpt-4o-mini", embedding_model="text-embedding-3-small")


def test_rate_limit_is_retried_with_backoff(caplog):
    caplog.set_level("INFO")
    fake = FakeOpenAIClient(replies=["ok"], errors=[make_rate_limit_error(), make_rate_limit_error()])
    sleeps = []
    assert chat_completion(fake, "gpt-4o-mini", MSGS, sleep=sleeps.append) == "ok"
    assert sleeps == [1.0, 2.0] and len(fake.calls) == 3
    assert "event=llm.retry reason=rate_limit attempt=1 delay=1.0" in caplog.text


def test_rate_limit_gives_up_after_max_attempts():
    fake = FakeOpenAIClient(errors=[make_rate_limit_error()] * 3)
    sleeps = []
    with pytest.raises(openai.RateLimitError):
        chat_completion(fake, "gpt-4o-mini", MSGS, sleep=sleeps.append)
    assert sleeps == [1.0, 2.0] and len(fake.calls) == 3


def test_auth_error_is_not_retried(caplog):
    caplog.set_level("INFO")
    fake = FakeOpenAIClient(errors=[make_auth_error()])
    with pytest.raises(openai.AuthenticationError):
        chat_completion(fake, "gpt-4o-mini", MSGS, sleep=lambda s: None)
    assert len(fake.calls) == 1
    assert "event=llm.auth_failed model=gpt-4o-mini" in caplog.text


def test_connection_error_is_not_retried():
    fake = FakeOpenAIClient(errors=[make_connection_error()])
    with pytest.raises(openai.APIConnectionError):
        chat_completion(fake, "gpt-4o-mini", MSGS)
    assert len(fake.calls) == 1


def test_none_content_becomes_empty_string():
    assert chat_completion(FakeOpenAIClient(replies=[None]), "gpt-4o-mini", MSGS) == ""


def test_check_connection_ok_and_auth_failure(caplog):
    caplog.set_level("INFO")
    assert check_connection(FakeOpenAIClient(replies=["OK"]), S) == {"ok": True, "model": "gpt-4o-mini", "error": ""}
    bad = check_connection(FakeOpenAIClient(errors=[make_auth_error()]), S)
    assert bad["ok"] is False and bad["error"] == "authentication"
    assert "event=llm.check target=chat ok=False model=gpt-4o-mini error=authentication" in caplog.text


def test_check_connection_reports_missing_key():
    result = check_connection(settings=dataclasses.replace(S, llm_api_key=""))
    assert result == {"ok": False, "model": "gpt-4o-mini", "error": "not_configured"}


def test_check_embeddings_reports_dimensions():
    result = check_embeddings(FakeOpenAIClient(), S)
    assert result == {"ok": True, "model": "text-embedding-3-small", "dims": 64, "error": ""}


def test_403_before_any_success_is_forbidden_not_budget():
    bad = check_connection(FakeOpenAIClient(errors=[make_permission_error()]), S)
    assert bad["error"] == "forbidden"


def test_403_after_a_success_is_budget_exhausted():
    fake = FakeOpenAIClient(replies=["OK"], errors=[])
    assert check_connection(fake, S)["ok"] is True          # baseline: key + model pair is now verified
    fake.errors.append(make_permission_error())
    assert check_connection(fake, S)["error"] == "budget_exhausted"
    assert error_code(make_permission_error(), "embedding", "text-embedding-3-small") == "forbidden"
