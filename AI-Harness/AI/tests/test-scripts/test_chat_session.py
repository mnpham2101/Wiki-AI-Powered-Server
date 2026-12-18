# AI/tests/test-scripts/test_chat_session.py
import dataclasses
import json
from pathlib import Path

import pytest

from ai_service.config import get_settings
from ai_service.llm.chat import ChatSession, ask_once, count_tokens, trim_history
from ai_service.llm.fakes import FakeOpenAIClient, make_auth_error

ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p1b"
SCRIPT = json.loads((ASSETS / "chat_script.json").read_text(encoding="utf-8"))
MODEL = "gpt-4o-mini"
SYSTEM = SCRIPT["system_prompt"]


def test_single_prompt_returns_reply_and_sends_system_plus_user():
    sp = SCRIPT["single_prompt"]
    fake = FakeOpenAIClient(replies=[sp["fake_reply"]])
    s = dataclasses.replace(get_settings(), chat_model=MODEL)
    assert ask_once(sp["user"], system_prompt=SYSTEM, client=fake, settings=s) == sp["fake_reply"]
    assert fake.calls[0]["model"] == MODEL
    assert fake.calls[0]["messages"] == [{"role": "system", "content": SYSTEM},
                                         {"role": "user", "content": sp["user"]}]


def test_turn_two_resends_turn_one_user_and_assistant(caplog):
    caplog.set_level("INFO")
    t1, t2 = SCRIPT["multi_turn"]["turns"]
    fake = FakeOpenAIClient(replies=[t1["fake_reply"], t2["fake_reply"]])
    session = ChatSession("s1", fake, MODEL, owner_id="alice", system_prompt=SYSTEM)
    session.ask(t1["user"])
    assert session.ask(t2["user"]) == t2["expect_contains"]
    assert fake.calls[1]["messages"] == [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": t1["user"]},
        {"role": "assistant", "content": t1["fake_reply"]},
        {"role": "user", "content": t2["user"]},
    ]
    assert len(session.messages) == 5 and session.turns == 2
    assert "event=chat.turn session=s1 turn=2 messages=5" in caplog.text


def test_sessions_do_not_share_history():
    iso = SCRIPT["isolation"]
    fake = FakeOpenAIClient(replies=[iso["session_a_fake_reply"], iso["session_b_fake_reply"]])
    a = ChatSession("a", fake, MODEL, owner_id="alice", system_prompt=SYSTEM)
    b = ChatSession("b", fake, MODEL, owner_id="alice", system_prompt=SYSTEM)
    a.ask(iso["session_a_user"])
    b.ask(iso["session_b_user"])
    sent_by_b = fake.calls[1]["messages"]
    assert len(sent_by_b) == 2
    assert all(iso["must_not_contain"] not in m["content"] for m in sent_by_b)


def test_history_is_trimmed_to_token_budget(caplog):
    caplog.set_level("INFO")
    tr = SCRIPT["trimming"]
    fake = FakeOpenAIClient(default_reply=tr["fake_reply"])
    session = ChatSession("s-trim", fake, MODEL, owner_id="alice", system_prompt=SYSTEM,
                          max_history_tokens=tr["max_history_tokens"])
    for text in tr["filler_turns"]:
        session.ask(text)
    last_sent = fake.calls[-1]["messages"]
    assert last_sent[0] == {"role": "system", "content": SYSTEM}
    assert last_sent[-1]["content"] == tr["filler_turns"][-1]
    assert count_tokens(last_sent, MODEL) <= tr["max_history_tokens"]
    assert all("MARKER-T1" not in m["content"] for m in last_sent)
    assert "event=chat.trimmed session=s-trim" in caplog.text


def test_trim_keeps_system_and_newest_user_even_over_budget():
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "old"},
            {"role": "assistant", "content": "ok"}, {"role": "user", "content": "new question"}]
    assert trim_history(msgs, max_tokens=1, model=MODEL) == [msgs[0], msgs[-1]]
    assert trim_history(msgs, max_tokens=10_000, model=MODEL) == msgs


def test_failed_call_does_not_keep_unanswered_message():
    session = ChatSession("s-err", FakeOpenAIClient(errors=[make_auth_error()]), MODEL,
                          owner_id="alice", system_prompt=SYSTEM)
    with pytest.raises(Exception):
        session.ask("hello")
    assert session.messages == [{"role": "system", "content": SYSTEM}] and session.turns == 0
