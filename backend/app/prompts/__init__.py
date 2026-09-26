"""ASPICE system prompts and PromptRegistry (TASK-304).

Public API — one entry per subtask in ../../task_304_breakdown.md:
    ContextItem, ChatMessage, PromptTemplate, PromptRegistry, default_registry,
    PromptNotFound, PromptRenderError, format_context, FormattedContext.
"""
from .context import FormattedContext, format_context
from .models import ChatMessage, ContextItem, PromptNotFound, PromptRenderError, PromptTemplate
from .registry import PromptRegistry, default_registry

__all__ = [
    "ChatMessage", "ContextItem", "PromptTemplate", "PromptRegistry", "default_registry",
    "PromptNotFound", "PromptRenderError", "FormattedContext", "format_context",
]
