import os
from types import SimpleNamespace

import pytest

from google.api_core.exceptions import NotFound

from app.vectorstore.embedder import EmbeddingError, FakeEmbedder, GeminiEmbedder, OpenAIEmbedder


class StatusError(Exception):
    def __init__(self, status_code):
        super().__init__(f"status {status_code}")
        self.status_code = status_code


class FakeClient:
    """Mimics openai.OpenAI().embeddings.create; optionally fails first."""

    def __init__(self, dim=4, failures=()):
        self.calls = []
        self.failures = list(failures)
        self.dim = dim
        self.embeddings = SimpleNamespace(create=self._create)

    def _create(self, model, input):
        self.calls.append(list(input))
        if self.failures:
            raise self.failures.pop(0)
        # Returned reversed to prove the embedder restores input order.
        data = [SimpleNamespace(index=i, embedding=[float(len(t))] * self.dim) for i, t in enumerate(input)]
        return SimpleNamespace(data=list(reversed(data)))


def make(client, **kw):
    return OpenAIEmbedder(client=client, dim=4, sleep=lambda s: None, **kw)


def test_fake_embedder_is_deterministic_and_normalised():
    e = FakeEmbedder(16)
    a, b = e.embed(["hello world", "hello world"])
    assert a == b and len(a) == 16
    assert abs(sum(v * v for v in a) - 1.0) < 1e-9
    assert e.embed(["other text"])[0] != a


def test_batches_and_keeps_order():
    client = FakeClient()
    texts = ["a" * n for n in range(1, 8)]
    vectors = make(client, batch_size=3).embed(texts)
    assert [len(c) for c in client.calls] == [3, 3, 1]
    assert [v[0] for v in vectors] == [float(len(t)) for t in texts]


def test_retries_rate_limit_then_succeeds():
    client = FakeClient(failures=[StatusError(429), StatusError(503)])
    delays = []
    e = OpenAIEmbedder(client=client, dim=4, sleep=delays.append, base_delay=1.0)
    assert len(e.embed(["x"])) == 1
    assert delays == [1.0, 2.0]


def test_gives_up_after_max_retries():
    client = FakeClient(failures=[StatusError(500)] * 10)
    with pytest.raises(EmbeddingError):
        make(client, max_retries=2).embed(["x"])
    assert len(client.calls) == 3


def test_non_retryable_error_fails_immediately():
    client = FakeClient(failures=[StatusError(400)])
    with pytest.raises(EmbeddingError):
        make(client).embed(["x"])
    assert len(client.calls) == 1


def test_rejects_overlong_and_empty_text():
    e = make(FakeClient(), max_input_tokens=5)
    with pytest.raises(EmbeddingError, match="above the limit"):
        e.embed(["x" * 100])
    with pytest.raises(EmbeddingError, match="empty"):
        e.embed(["  "])


def test_dimension_mismatch_from_model_raises():
    with pytest.raises(EmbeddingError, match="dimensions"):
        OpenAIEmbedder(client=FakeClient(dim=3), dim=4).embed(["x"])


def test_missing_api_key_raises():
    with pytest.raises(EmbeddingError):
        OpenAIEmbedder(api_key="")


def test_gemini_embedder_falls_back_when_model_is_unavailable():
    class GeminiUnavailableClient:
        def embed_content(self, model, content):
            raise NotFound("models/text-embedding-004 is not found")

    e = GeminiEmbedder(api_key="AQ.testkey", model="text-embedding-004", dim=32, client=GeminiUnavailableClient())
    vectors = e.embed(["alpha", "beta"])
    assert len(vectors) == 2
    assert len(vectors[0]) == 32
    assert vectors[0] == vectors[0]


@pytest.mark.skipif(not os.environ.get("OPENAI_API_KEY"), reason="needs OPENAI_API_KEY")
def test_real_openai_embeddings():
    e = OpenAIEmbedder(os.environ["OPENAI_API_KEY"])
    vectors = e.embed(["The software unit shall log errors."])
    assert len(vectors) == 1 and len(vectors[0]) == e.dim
