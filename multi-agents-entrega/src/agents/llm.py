"""Fábrica compartilhada do modelo ChatOpenAI."""
from __future__ import annotations

from langchain_openai import ChatOpenAI

from config.settings import Settings, load_settings


def build_llm(settings: Settings | None = None) -> ChatOpenAI:
    """Instancia ChatOpenAI a partir das configurações do projeto."""
    cfg = settings or load_settings()
    kwargs: dict = {
        "model": cfg.openai_model,
        "temperature": cfg.openai_temperature,
        "timeout": 60,
        "max_retries": 1,
    }
    if cfg.openai_reasoning_effort:
        kwargs["reasoning_effort"] = cfg.openai_reasoning_effort
    return ChatOpenAI(**kwargs)
