from __future__ import annotations

import pytest

from app.agents.persona_loader import PERSONAS_DIR, PersonaError, load_persona, load_personas_dir


def test_load_persona_parses_frontmatter_and_body(tmp_path):
    path = tmp_path / "p.md"
    path.write_text("---\nname: demo\nmodel: gpt-x\n---\nYou are a demo agent.\n", encoding="utf-8")
    persona = load_persona(path)
    assert persona.name == "demo" and persona.model == "gpt-x"
    assert persona.system_prompt == "You are a demo agent."


def test_load_persona_defaults_model_when_absent(tmp_path):
    path = tmp_path / "p.md"
    path.write_text("---\nname: demo\n---\nBody.\n", encoding="utf-8")
    assert load_persona(path).model == "GPT-4o-mini"


def test_load_persona_rejects_missing_frontmatter(tmp_path):
    path = tmp_path / "p.md"
    path.write_text("Just text, no frontmatter.\n", encoding="utf-8")
    with pytest.raises(PersonaError, match="frontmatter"):
        load_persona(path)


def test_load_persona_rejects_unterminated_frontmatter(tmp_path):
    path = tmp_path / "p.md"
    path.write_text("---\nname: demo\nBody without a closing marker.\n", encoding="utf-8")
    with pytest.raises(PersonaError, match="unterminated"):
        load_persona(path)


def test_load_persona_rejects_missing_name(tmp_path):
    path = tmp_path / "p.md"
    path.write_text("---\nmodel: gpt-x\n---\nBody.\n", encoding="utf-8")
    with pytest.raises(PersonaError, match="name"):
        load_persona(path)


def test_load_persona_rejects_empty_body(tmp_path):
    path = tmp_path / "p.md"
    path.write_text("---\nname: demo\n---\n   \n", encoding="utf-8")
    with pytest.raises(PersonaError, match="empty"):
        load_persona(path)


def test_load_persona_rejects_missing_file(tmp_path):
    with pytest.raises(PersonaError, match="not found"):
        load_persona(tmp_path / "missing.md")


def test_load_persona_rejects_malformed_frontmatter_line(tmp_path):
    path = tmp_path / "p.md"
    path.write_text("---\nname demo\n---\nBody.\n", encoding="utf-8")
    with pytest.raises(PersonaError, match="malformed"):
        load_persona(path)


def test_load_personas_dir_rejects_duplicate_names(tmp_path):
    (tmp_path / "a.md").write_text("---\nname: dup\n---\nA.\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("---\nname: dup\n---\nB.\n", encoding="utf-8")
    with pytest.raises(PersonaError, match="duplicate"):
        load_personas_dir(tmp_path)


def test_shipped_personas_load_and_are_named_correctly():
    personas = load_personas_dir(PERSONAS_DIR)
    assert set(personas) == {"test_agent", "general", "traceability", "consistency", "verifiability"}
    assert "Test Agent" in personas["test_agent"].system_prompt
    for mode in ("general", "traceability", "consistency", "verifiability"):
        assert "Business Analyst" in personas[mode].system_prompt
