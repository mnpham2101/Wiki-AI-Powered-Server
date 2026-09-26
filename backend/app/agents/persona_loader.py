"""Loads an agent persona from a Markdown file: a `---` frontmatter header
(`name`, optional `model`) plus a system-prompt body.

Kept as plain, human-editable `.md` files rather than Python constants like
`app.prompts` (TASK-304): a persona is one free-form role instruction with no
templating, versioning or `$variable` substitution to validate, so the extra
machinery of `PromptRegistry` would not earn its keep here - a BA can open
and edit a persona file directly.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PERSONAS_DIR = Path(__file__).resolve().parent / "personas"
DEFAULT_MODEL = "GPT-4o-mini"


class PersonaError(ValueError):
    """A persona file is missing, unreadable or malformed."""


@dataclass(frozen=True)
class Persona:
    name: str
    model: str
    system_prompt: str


def load_persona(path: Path) -> Persona:
    """Parse one persona file. Raises `PersonaError` naming the file on any
    problem, rather than returning a partially-filled persona."""
    if not path.exists():
        raise PersonaError(f"{path}: persona file not found")
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise PersonaError(f"{path}: missing '---' frontmatter header")
    end = text.find("\n---\n", 4)
    if end == -1:
        raise PersonaError(f"{path}: unterminated frontmatter (missing closing '---')")
    header, body = text[4:end], text[end + 5:]

    fields: dict[str, str] = {}
    for line in header.splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        if not sep:
            raise PersonaError(f"{path}: malformed frontmatter line {line!r}, expected 'key: value'")
        fields[key.strip()] = value.strip()
    if not fields.get("name"):
        raise PersonaError(f"{path}: frontmatter is missing 'name'")

    system_prompt = body.strip()
    if not system_prompt:
        raise PersonaError(f"{path}: system prompt body is empty")
    return Persona(name=fields["name"], model=fields.get("model", DEFAULT_MODEL), system_prompt=system_prompt)


def load_personas_dir(directory: Path = PERSONAS_DIR) -> dict[str, Persona]:
    """Every `*.md` persona in `directory`, keyed by its declared `name`."""
    personas: dict[str, Persona] = {}
    for path in sorted(directory.glob("*.md")):
        persona = load_persona(path)
        if persona.name in personas:
            raise PersonaError(f"{path}: duplicate persona name {persona.name!r}")
        personas[persona.name] = persona
    return personas
