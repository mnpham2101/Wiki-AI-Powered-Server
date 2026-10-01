"""PromptRegistry: versioned prompt templates and deterministic rendering.

Storage decision: templates are Python constants (module-level strings in this
package), not files. They ship with the code, need no package-data handling and
are reviewed in the same diff as their tests. Substitution is `string.Template`
(`$name`) only: no expressions, no loops, no eval. Substituted values are never
re-scanned, so `$x` or `{x}` inside a question or context stays literal.
The loader checks every `$variable` used is declared and supported.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from string import Template

from .context import format_context
from .guidance import process_guidance
from .models import ChatMessage, ContextItem, PromptNotFound, PromptRenderError, PromptTemplate

# Placeholders the registry fills on render.
SUPPORTED_VARIABLES = frozenset({"context", "question", "process_guidance"})
DEFAULT_CONTEXT_BUDGET = 12000  # characters of formatted context
PROMPT_ALIASES = {
    "general": "general_qa",
    "general_qa": "general_qa",
    "qa": "general_qa",
    "default": "general_qa",
}


def template_variables(text: str) -> set[str]:
    """Names of the `$placeholders` in `text`; raises PromptRenderError on a stray `$`."""
    names: set[str] = set()
    for match in Template.pattern.finditer(text):
        if match.group("invalid") is not None:
            raise PromptRenderError(f"invalid '$' placeholder in template text near {text[match.start():match.start() + 20]!r}")
        name = match.group("named") or match.group("braced")
        if name:
            names.add(name)
    return names


def _validate(template: PromptTemplate) -> None:
    where = f"template {template.name}@{template.version}"
    if not template.version.isdigit():
        raise PromptRenderError(f"{where}: version must be a decimal integer")
    used = template_variables(template.system) | template_variables(template.user)
    undeclared = used - set(template.variables)
    if undeclared:
        raise PromptRenderError(f"{where}: undeclared variable(s) {sorted(undeclared)}")
    unsupported = set(template.variables) - SUPPORTED_VARIABLES
    if unsupported:
        raise PromptRenderError(f"{where}: unsupported variable(s) {sorted(unsupported)}")


class PromptRegistry:
    def __init__(self, templates: Iterable[PromptTemplate], *, context_budget: int = DEFAULT_CONTEXT_BUDGET) -> None:
        self.context_budget = context_budget
        self._templates: dict[str, dict[int, PromptTemplate]] = {}
        for template in templates:
            _validate(template)
            versions = self._templates.setdefault(template.name, {})
            if int(template.version) in versions:
                raise PromptRenderError(f"duplicate template {template.name}@{template.version}")
            versions[int(template.version)] = template

    @staticmethod
    def _resolve_name(name: str) -> str:
        return PROMPT_ALIASES.get(name.strip().lower(), name)

    def names(self) -> list[str]:
        return sorted(self._templates)

    def versions(self, name: str) -> list[str]:
        resolved_name = self._resolve_name(name)
        if resolved_name not in self._templates:
            raise PromptNotFound(f"unknown prompt template {name!r}; known: {self.names()}")
        return [str(v) for v in sorted(self._templates[resolved_name])]

    def get(self, name: str, version: str | None = None) -> PromptTemplate:
        resolved_name = self._resolve_name(name)
        versions = self._templates.get(resolved_name)
        if versions is None:
            raise PromptNotFound(f"unknown prompt template {name!r}; known: {self.names()}")
        if version is None:
            return versions[max(versions)]
        if not str(version).isdigit() or int(version) not in versions:
            raise PromptNotFound(f"template {name!r} has no version {version!r}; known: {self.versions(name)}")
        return versions[int(version)]

    def render(self, name: str, *, question: str, contexts: Sequence[ContextItem],
               process_id: str | None = None, version: str | None = None) -> list[ChatMessage]:
        template = self.get(name, version)
        if not question or not question.strip():
            raise PromptRenderError("question must not be empty")
        values = {
            "context": format_context(contexts, self.context_budget).text,
            "question": question,
            "process_guidance": process_guidance(process_id),
        }
        try:
            system = Template(template.system).substitute(values)
            user = Template(template.user).substitute(values)
        except KeyError as exc:  # pragma: no cover - guarded by _validate
            raise PromptRenderError(f"{template.name}@{template.version}: missing variable {exc}") from exc
        return [ChatMessage("system", system), ChatMessage("user", user)]


def default_registry(*, context_budget: int = DEFAULT_CONTEXT_BUDGET) -> PromptRegistry:
    """Registry with every shipped template."""
    from .templates import TEMPLATES

    return PromptRegistry(TEMPLATES, context_budget=context_budget)
