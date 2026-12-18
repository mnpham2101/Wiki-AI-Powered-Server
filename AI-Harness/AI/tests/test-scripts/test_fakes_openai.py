import math

import openai
import pytest

from ai_service.llm.fakes import (FAKE_DIM, FakeOpenAIClient, fake_embed, make_auth_error,
                          make_connection_error, make_permission_error, make_rate_limit_error)


def _reply(client, messages):
    return client.chat.completions.create(model="gpt-4o-mini", messages=messages).choices[0].message.content


def test_replies_in_order_then_default():
    fake = FakeOpenAIClient(replies=["one", "two"])
    msgs = [{"role": "user", "content": "hi"}]
    assert [_reply(fake, msgs) for _ in range(3)] == ["one", "two", "fake reply"]
    assert len(fake.calls) == 3 and fake.calls[0]["model"] == "gpt-4o-mini"


def test_records_a_copy_of_messages():
    fake = FakeOpenAIClient(replies=["ok"])
    msgs = [{"role": "user", "content": "first"}]
    _reply(fake, msgs)
    msgs.append({"role": "assistant", "content": "ok"})
    assert fake.calls[0]["messages"] == [{"role": "user", "content": "first"}]


def test_errors_are_raised_first_and_calls_still_recorded():
    fake = FakeOpenAIClient(replies=["ok"], errors=[make_rate_limit_error()])
    with pytest.raises(openai.RateLimitError):
        _reply(fake, [{"role": "user", "content": "x"}])
    assert _reply(fake, [{"role": "user", "content": "x"}]) == "ok"
    assert len(fake.calls) == 2


def test_embeddings_create_accepts_str_and_list():
    fake = FakeOpenAIClient()
    one = fake.embeddings.create(model="text-embedding-3-small", input="hello world")
    many = fake.embeddings.create(model="text-embedding-3-small", input=["hello world", "bye"])
    assert len(one.data) == 1 and len(many.data) == 2
    assert one.data[0].embedding == many.data[0].embedding
    assert fake.embedding_calls[1]["input"] == ["hello world", "bye"]


def test_fake_embed_is_deterministic_and_normalised():
    v = fake_embed("Warranty covers parts")
    assert v == fake_embed("warranty COVERS parts!")
    assert len(v) == FAKE_DIM
    assert math.isclose(sum(x * x for x in v), 1.0)
    assert fake_embed("") == [1.0] + [0.0] * (FAKE_DIM - 1)


def test_error_factories_build_real_openai_errors():
    assert make_rate_limit_error().status_code == 429
    assert make_auth_error().status_code == 401
    assert make_permission_error().status_code == 403
    assert isinstance(make_connection_error(), openai.APIConnectionError)
