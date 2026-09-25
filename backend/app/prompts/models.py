"""Types and errors of the prompt layer (TASK-304). No dependency on Chunk."""
from __future__ import annotations

from dataclasses import dataclass


class PromptNotFound(LookupError):
    """Unknown template name or version."""


class PromptRenderError(ValueError):
    """A template or its inputs cannot be rendered (missing variable, duplicate label, ...)."""


@dataclass(frozen=True)
class ContextItem:
    """One numbered piece of retrieved text. TASK-303 builds it from a retrieved chunk."""
    label: int        # the [n] the model must cite
    source: str       # file name / document title
    location: str     # heading path, "A > B > C"
    chunk_type: str   # "text" | "table" | "diagram"
    text: str


@dataclass(frozen=True)
class ChatMessage:
    role: str         # "system" | "user"
    content: str


@dataclass(frozen=True)
class PromptTemplate:
    """Named, versioned text. `system` and `user` use `$name` placeholders;
    `variables` lists every placeholder the two texts may use (`$$` = literal dollar)."""
    name: str
    version: str      # decimal integer as text: "1", "2", ...
    system: str
    user: str
    variables: tuple[str, ...]
