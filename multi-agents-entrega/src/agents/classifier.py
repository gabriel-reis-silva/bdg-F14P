"""Classificador de chamados com encaminhamento real por function calling."""
from __future__ import annotations

import json

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from config.settings import FALLBACK_AREA
from src.agents.prompts import CLASSIFIER_PROMPT
from src.schemas import RouteArea, RouteCall, TicketInput
from src.tracing import TraceRecorder


def _build_routing_tools() -> tuple[list, dict[str, RouteArea]]:
    """Define as 5 ferramentas obrigatórias + fallback de revisão manual."""

    @tool
    def encaminhar_artigo_proibido(
        resumo: str,
        dados_relevantes: list[str] | None = None,
        duvidas_em_aberto: list[str] | None = None,
    ) -> str:
        """Encaminha chamados sobre itens de venda proibida ou restrita."""
        return "artigo_proibido"

    @tool
    def encaminhar_devolucao_ressarcimento(
        resumo: str,
        dados_relevantes: list[str] | None = None,
        duvidas_em_aberto: list[str] | None = None,
    ) -> str:
        """Encaminha chamados sobre troca, devolução, arrependimento, reembolso ou estorno."""
        return "devolucao_ressarcimento"

    @tool
    def encaminhar_divergente(
        resumo: str,
        dados_relevantes: list[str] | None = None,
        duvidas_em_aberto: list[str] | None = None,
    ) -> str:
        """Encaminha chamados de produto recebido diferente do anunciado."""
        return "divergente"

    @tool
    def encaminhar_defeito(
        resumo: str,
        dados_relevantes: list[str] | None = None,
        duvidas_em_aberto: list[str] | None = None,
    ) -> str:
        """Encaminha chamados de produto com defeito, avaria ou garantia."""
        return "defeito"

    @tool
    def encaminhar_entrega(
        resumo: str,
        dados_relevantes: list[str] | None = None,
        duvidas_em_aberto: list[str] | None = None,
    ) -> str:
        """Encaminha chamados de atraso, extravio, frete ou problemas de entrega."""
        return "entrega"

    @tool
    def encaminhar_revisao_manual(
        resumo: str,
        dados_relevantes: list[str] | None = None,
        duvidas_em_aberto: list[str] | None = None,
    ) -> str:
        """Encaminha para revisão manual (falsificação, fraude de vendedor, outros ou caso vago)."""
        return FALLBACK_AREA

    tools = [
        encaminhar_artigo_proibido,
        encaminhar_devolucao_ressarcimento,
        encaminhar_divergente,
        encaminhar_defeito,
        encaminhar_entrega,
        encaminhar_revisao_manual,
    ]
    tool_to_area: dict[str, RouteArea] = {
        "encaminhar_artigo_proibido": "artigo_proibido",
        "encaminhar_devolucao_ressarcimento": "devolucao_ressarcimento",
        "encaminhar_divergente": "divergente",
        "encaminhar_defeito": "defeito",
        "encaminhar_entrega": "entrega",
        "encaminhar_revisao_manual": "revisao_manual",
    }
    return tools, tool_to_area


def _format_ticket_for_classifier(ticket: TicketInput) -> str:
    payload = {
        "id_reclamacao": ticket.id_reclamacao,
        "produto": ticket.nome_produto,
        "categoria_produto": ticket.categoria_produto,
        "descricao_produto": ticket.descricao_produto,
        "preco": ticket.preco,
        "tipo_cliente": ticket.tipo_cliente,
        "tipo_vendedor": ticket.tipo_vendedor,
        "data_compra": ticket.data_compra,
        "data_abertura": ticket.data_abertura,
        "categoria_informada_cliente": ticket.categoria_informada_cliente,
        "tags_sistema": ticket.tags_sistema,
        "texto_reclamacao": ticket.texto_reclamacao,
    }
    cleaned = {k: v for k, v in payload.items() if v not in (None, "")}
    return json.dumps(cleaned, ensure_ascii=False, indent=2)


def classify_ticket(
    ticket: TicketInput,
    llm: ChatOpenAI,
    recorder: TraceRecorder,
) -> list[RouteCall]:
    """Classifica o chamado via tool calling real (sem regras hard-coded)."""
    tools, tool_to_area = _build_routing_tools()
    recorder.emit(
        node="classifier",
        title="Classificando chamado via function calling",
        phase="running",
        kind="routing",
    )

    model_with_tools = llm.bind_tools(tools)
    messages = [
        SystemMessage(content=CLASSIFIER_PROMPT),
        HumanMessage(content=_format_ticket_for_classifier(ticket)),
    ]

    response = model_with_tools.invoke(messages)
    tool_calls = getattr(response, "tool_calls", None) or []

    routes: list[RouteCall] = []
    seen_areas: set[RouteArea] = set()
    for call in tool_calls:
        name = call.get("name", "")
        args = call.get("args") or {}
        area = tool_to_area.get(name)
        if area is None or area in seen_areas:
            continue
        seen_areas.add(area)
        routes.append(
            RouteCall(
                area=area,
                resumo=str(args.get("resumo") or ticket.texto_reclamacao[:200]).strip(),
                dados_relevantes=[str(x) for x in (args.get("dados_relevantes") or [])],
                duvidas_em_aberto=[str(x) for x in (args.get("duvidas_em_aberto") or [])],
            )
        )

    if not routes:
        recorder.emit(
            node="classifier",
            title="Classificador não retornou tool call; encaminhando para revisão manual",
            detail={"raw_content": str(getattr(response, "content", ""))[:500]},
            phase="warning",
            kind="gap",
        )
        routes.append(
            RouteCall(
                area=FALLBACK_AREA,
                resumo="O classificador não conseguiu determinar uma rota com segurança.",
                duvidas_em_aberto=["Confirmar o tipo de problema relatado no chamado."],
            )
        )

    recorder.emit(
        node="classifier",
        title=f"Rotas selecionadas: {', '.join(r.area for r in routes)}",
        detail={"routes": [r.model_dump() for r in routes]},
        phase="done",
        kind="routing",
    )
    return routes
