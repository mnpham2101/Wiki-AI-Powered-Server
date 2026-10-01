import pytest

from app.prompts import (ChatMessage, ContextItem, PromptNotFound, PromptRegistry, PromptRenderError,
                         PromptTemplate)

CTX = [ContextItem(1, "a.md", "A > B", "text", "REQ-1: shall $x {y}")]


def tpl(version="1", system="sys", user="Q: $question\n$context", variables=("question", "context"), name="demo"):
    return PromptTemplate(name, version, system, user, tuple(variables))


def test_names_get_latest_and_explicit_version():
    reg = PromptRegistry([tpl("1"), tpl("10", system="ten"), tpl("2", system="two")])
    assert reg.names() == ["demo"]
    assert reg.get("demo").version == "10"  # numeric, not lexicographic
    assert reg.get("demo", "2").system == "two"
    assert reg.versions("demo") == ["1", "2", "10"]


def test_unknown_name_and_version():
    reg = PromptRegistry([tpl()])
    with pytest.raises(PromptNotFound, match="unknown prompt template 'nope'"):
        reg.get("nope")
    with pytest.raises(PromptNotFound, match="no version '9'"):
        reg.get("demo", "9")
    with pytest.raises(PromptNotFound):
        reg.render("nope", question="q", contexts=[])


def test_prompt_aliases_resolve_to_registered_templates():
    reg = PromptRegistry([tpl(name="general_qa"), tpl(name="traceability", version="2")])
    assert reg.get("general") == reg.get("general_qa")
    assert reg.get("general", "1") == reg.get("general_qa", "1")


def test_loader_rejects_undeclared_unsupported_and_stray_dollar():
    with pytest.raises(PromptRenderError, match="undeclared"):
        PromptRegistry([tpl(user="$question $other")])
    with pytest.raises(PromptRenderError, match="unsupported"):
        PromptRegistry([tpl(variables=("question", "context", "bogus"))])
    with pytest.raises(PromptRenderError, match="invalid"):
        PromptRegistry([tpl(system="costs 5$ total")])
    with pytest.raises(PromptRenderError, match="duplicate"):
        PromptRegistry([tpl(), tpl()])


def test_render_returns_system_and_user_and_keeps_dollar_literal():
    msgs = PromptRegistry([tpl()]).render("demo", question="what $HOME {q}?", contexts=CTX)
    assert [m.role for m in msgs] == ["system", "user"]
    assert isinstance(msgs[0], ChatMessage)
    assert "what $HOME {q}?" in msgs[1].content
    assert "shall $x {y}" in msgs[1].content


def test_render_is_deterministic_and_rejects_blank_question():
    reg = PromptRegistry([tpl()])
    assert reg.render("demo", question="q", contexts=CTX) == reg.render("demo", question="q", contexts=CTX)
    with pytest.raises(PromptRenderError, match="question"):
        reg.render("demo", question="  ", contexts=CTX)
