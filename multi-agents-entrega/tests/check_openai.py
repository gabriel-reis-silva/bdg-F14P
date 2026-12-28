"""Teste simples e seguro da chave OPENAI_API_KEY configurada no .env local.

Uso (a partir da raiz do repositório):
    PYTHONPATH=multi-agents-entrega multi-agents/FIAP_MBA_AIE_AMI/.venv/bin/python multi-agents-entrega/tests/check_openai.py
"""
from __future__ import annotations

import os
import sys
import time

from langchain_openai import ChatOpenAI

from config.settings import load_settings


def main() -> int:
    settings = load_settings()
    if not os.getenv("OPENAI_API_KEY", "").strip():
        print("ERRO: OPENAI_API_KEY não encontrada ou vazia no .env.")
        return 1

    print(f"Modelo configurado: {settings.openai_model}")
    kwargs = {
        "model": settings.openai_model,
        "temperature": settings.openai_temperature,
        "timeout": 30,
        "max_retries": 0,
    }
    if settings.openai_reasoning_effort:
        kwargs["reasoning_effort"] = settings.openai_reasoning_effort

    llm = ChatOpenAI(**kwargs)
    start = time.perf_counter()
    try:
        response = llm.invoke("Responda apenas com a palavra: OK")
    except Exception as exc:
        print(f"FALHA na chamada à OpenAI ({type(exc).__name__}): {exc}")
        return 1

    elapsed_ms = (time.perf_counter() - start) * 1000
    print(f"SUCESSO em {elapsed_ms:.0f} ms | Resposta: {response.content!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
