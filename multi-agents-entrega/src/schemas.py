"""Contratos Pydantic compartilhados entre classificador, especialistas, RAG e interfaces."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from config.settings import FORBIDDEN_EVAL_COLUMNS

BusinessArea = Literal[
    "artigo_proibido",
    "devolucao_ressarcimento",
    "divergente",
    "defeito",
    "entrega",
]

RouteArea = Literal[
    "artigo_proibido",
    "devolucao_ressarcimento",
    "divergente",
    "defeito",
    "entrega",
    "revisao_manual",
]

TicketStatus = Literal[
    "resolvido",
    "pendente_dados",
    "impedido",
    "fora_de_escopo",
    "erro",
]

TracePhase = Literal["running", "done", "warning", "error"]
TraceKind = Literal[
    "node",
    "routing",
    "tool",
    "source",
    "specialist",
    "synthesis",
    "gap",
    "system",
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class TicketInput(BaseModel):
    """Entrada normalizada de um chamado (sem colunas de gabarito)."""

    model_config = ConfigDict(extra="ignore")

    texto_reclamacao: str = Field(min_length=1, description="Relato principal do cliente.")
    id_reclamacao: str | None = None
    id_cliente: str | None = None
    tipo_cliente: str | None = None
    id_produto: str | None = None
    nome_produto: str | None = None
    descricao_produto: str | None = None
    categoria_produto: str | None = None
    preco: str | float | None = None
    vendedor: str | None = None
    tipo_vendedor: str | None = None
    avaliacao_produto: str | float | None = None
    data_compra: str | None = Field(
        default=None,
        description="Data da compra (YYYY-MM-DD), usada para vigência das políticas.",
    )
    data_abertura: str | None = Field(
        default=None,
        description="Data de abertura do chamado (YYYY-MM-DD).",
    )
    categoria_informada_cliente: str | None = None
    tags_sistema: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _reject_forbidden_columns(cls, data: Any) -> Any:
        """Bloqueia vazamento acidental de colunas de avaliação no runtime."""
        if isinstance(data, dict):
            leaked = FORBIDDEN_EVAL_COLUMNS.intersection(data.keys())
            if leaked:
                names = ", ".join(sorted(leaked))
                raise ValueError(
                    f"Colunas de avaliação não podem entrar no TicketInput: {names}"
                )
        return data


class RouteCall(BaseModel):
    """Decisão real de encaminhamento produzida por function calling."""

    area: RouteArea
    resumo: str = Field(min_length=1)
    dados_relevantes: list[str] = Field(default_factory=list)
    duvidas_em_aberto: list[str] = Field(default_factory=list)


class Evidence(BaseModel):
    """Trecho real recuperado pelo RAG a partir dos documentos em data/documentos/."""

    doc_id: str
    titulo: str
    section: str = ""
    content: str
    score: float = Field(ge=0.0)
    publico: str = ""
    vigencia: str = ""
    vigente_na_compra: bool | None = Field(
        default=None,
        description="True/False quando avaliado contra data_compra; None se sem vigência ou sem data.",
    )


class SpecialistResult(BaseModel):
    """Retorno estruturado interno de um subagente especialista ou da revisão manual."""

    area: RouteArea
    status: TicketStatus
    summary: str
    evidences: list[Evidence] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    internal_notes: str = Field(
        default="",
        description="Notas internas entre agentes; não expostas diretamente ao cliente.",
    )


class FinalResponse(BaseModel):
    """Resposta final entregue ao usuário (CLI ou Web UI)."""

    execution_id: str
    session_id: str
    status: TicketStatus
    areas_consulted: list[RouteArea] = Field(default_factory=list)
    message: str
    next_steps: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Lista concisa das fontes usadas (doc_id, titulo, vigencia).",
    )
    trace_file: str = ""


class TraceEvent(BaseModel):
    """Evento estruturado de auditoria do fluxo."""

    timestamp: str = Field(default_factory=utc_now_iso)
    execution_id: str
    session_id: str
    node: str
    kind: TraceKind = "node"
    phase: TracePhase = "done"
    title: str
    detail: dict[str, Any] = Field(default_factory=dict)
