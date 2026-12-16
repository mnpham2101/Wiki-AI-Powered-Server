"""Check the chat key and the embedding key against LLM_BASE_URL. Never prints a key."""
import sys
import openai
from openai import OpenAI
from ai_service.config import get_settings

envirSettings = get_settings()
base_url = envirSettings.llm_base_url or None
ok = True

## test OpenAI chat key by creating a chat completion with a simple prompt
try:
    chat = OpenAI(api_key=envirSettings.llm_api_key, base_url=base_url)
    r = chat.chat.completions.create(
        model=envirSettings.chat_model, messages=[{"role": "user", "content": "Reply with OK"}], max_tokens=5)
    print(f"chat:      OK  model={envirSettings.chat_model} reply={r.choices[0].message.content!r}")
except openai.APIError as e:
    ok = False
    print(f"chat:      FAILED {type(e).__name__}")

## test OpenAI embedding key by creating an embedding with a simple prompt
try:
    emb = OpenAI(api_key=envirSettings.embedding_api_key, base_url=base_url)
    v = emb.embeddings.create(model=envirSettings.embedding_model, input=["hello"]).data[0].embedding
    print(f"embedding: OK  model={envirSettings.embedding_model} dims={len(v)}")
except openai.APIError as e:
    ok = False
    print(f"embedding: FAILED {type(e).__name__}")

sys.exit(0 if ok else 1)