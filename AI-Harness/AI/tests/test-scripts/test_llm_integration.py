"""Integration tests for LLM client against the real API.

These tests require valid LLM_API_KEY and EMBEDDING_API_KEY in .env,
pointing to a live gateway. They are marked with @pytest.mark.live
and only run when explicitly requested with: pytest -m live
"""
import logging

import pytest

from ai_service.llm import client as llm


@pytest.mark.live
def test_chat_completion_with_real_api(caplog):
    """Verify chat_completion works end-to-end with the real LLM API.

    Tests that:
    - API keys and gateway URL are configured
    - OpenAI client can connect and authenticate
    - chat_completion returns a non-empty response
    - Retry logic (if needed) works transparently
    """
    caplog.set_level("INFO")

    client = llm.get_openai_client()
    model = "gpt-4o-mini"
    messages = [{"role": "user", "content": "Say hello briefly and tell me what 2+2 is."}]

    response = llm.chat_completion(client, model, messages)

    # Log the response so user can see the AI's answer
    logging.getLogger("ai.chat").info("AI Response: %s", response)
    print(f"\n✓ Chat completion successful!\nAI Response: {response}\n")

    assert response, "Expected a non-empty response from the API"
    assert len(response) > 0, "Response should not be empty"
