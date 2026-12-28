"""Configurações centralizadas do sistema multiagente com RAG."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DOCS_DIR = DATA_DIR / "documentos"
MANIFEST_PATH = DOCS_DIR / "manifest.json"
TICKETS_CSV_PATH = DATA_DIR / "chamados-clientes.csv"
EXTRA_QUESTIONS_CSV_PATH = DATA_DIR / "perguntas-atendimento.csv"

RUNTIME_DIR = ROOT_DIR / "runtime"
DEFAULT_TRACE_DIR = RUNTIME_DIR / "traces"

# Regra crítica (data/README): estas colunas servem APENAS para avaliação em eval/.
FORBIDDEN_EVAL_COLUMNS: frozenset[str] = frozenset(
    {"documento_referencia", "trecho_referencia"}
)

# As 5 áreas de negócio obrigatórias com RAG (task.md).
BUSINESS_AREAS: tuple[str, ...] = (
    "artigo_proibido",
    "devolucao_ressarcimento",
    "divergente",
    "defeito",
    "entrega",
)

# Rota de fallback sem RAG para casos fora do escopo dos 5 agentes (ex.: falsificado, fraude_vendedor, outros).
FALLBACK_AREA = "revisao_manual"


@dataclass(frozen=True)
class Settings:
    """Fotografia imutável das configurações em tempo de execução."""

    openai_model: str
    openai_temperature: float
    openai_reasoning_effort: str | None
    rag_top_k: int
    rag_min_score: float
    trace_dir: Path
    docs_dir: Path = DOCS_DIR
    manifest_path: Path = MANIFEST_PATH
    tickets_csv_path: Path = TICKETS_CSV_PATH

    def public_snapshot(self) -> dict:
        """Retorna snapshot seguro para registro em trace (sem segredos)."""
        return {
            "openai_model": self.openai_model,
            "openai_temperature": self.openai_temperature,
            "openai_reasoning_effort": self.openai_reasoning_effort,
            "rag_top_k": self.rag_top_k,
            "rag_min_score": self.rag_min_score,
            "trace_dir": str(self.trace_dir),
        }


def load_settings(env_path: Path | None = None) -> Settings:
    """Carrega variáveis de ambiente (sem exigir chave para módulos offline)."""
    load_dotenv(env_path or ROOT_DIR / ".env", override=False)

    trace_raw = os.getenv("TRACE_DIR", "").strip()
    trace_dir = Path(trace_raw) if trace_raw else DEFAULT_TRACE_DIR
    if not trace_dir.is_absolute():
        trace_dir = ROOT_DIR / trace_dir

    effort = os.getenv("OPENAI_REASONING_EFFORT", "").strip() or None

    return Settings(
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
        openai_temperature=float(os.getenv("OPENAI_TEMPERATURE", "0")),
        openai_reasoning_effort=effort,
        rag_top_k=int(os.getenv("RAG_TOP_K", "4")),
        rag_min_score=float(os.getenv("RAG_MIN_SCORE", "0.05")),
        trace_dir=trace_dir,
    )
