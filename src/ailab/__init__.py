"""ailab: a small kit for building AI projects under a deadline.

    from ailab import ask, Agent, tool
"""
from .agent import Agent, Request, Run, Tool, console_approver, tool
from .guard import wrap
from .llm import LabError, Reply, Scripted, ToolCall, ask, embed, image, models, pdf, stream

__version__ = "0.1.0"

__all__ = [
    "Agent", "LabError", "Reply", "Request", "Run", "Scripted", "Tool", "ToolCall", "ask",
    "console_approver", "embed", "image", "models", "pdf", "stream", "tool", "wrap",
]
