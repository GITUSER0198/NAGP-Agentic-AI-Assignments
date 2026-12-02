"""Chat model factory (Gemini 3.5 Flash-Lite by default, set in config/settings.yaml)."""

from __future__ import annotations

import os

from langchain_core.language_models import BaseChatModel

from concierge import config


class MissingApiKey(RuntimeError):
    pass


def make_model() -> BaseChatModel:
    from langchain_google_genai import ChatGoogleGenerativeAI

    api_key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise MissingApiKey("Set GOOGLE_API_KEY in .env (see .env.example).")
    return ChatGoogleGenerativeAI(model=config.gemini_model(), google_api_key=api_key, temperature=0, max_retries=2)


def message_text(message) -> str:
    """Text content of a model message (plain string or a list of content parts)."""
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    parts = []
    for part in content or []:
        if isinstance(part, str):
            parts.append(part)
        elif isinstance(part, dict) and part.get("type") == "text":
            parts.append(part.get("text", ""))
    return "".join(parts)
