"""Subagentes especialistas com RAG (5 áreas obrigatórias) + fallback de revisão manual."""
from __future__ import annotations

import json

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from config.settings import FALLBACK_AREA, Settings
from src.agents.prompts import SPECIALIST_PROMPTS
from src.rag.retriever import Retriever
from src.schemas import Evidence, RouteCall, SpecialistResult, TicketInput, TicketStatus
from src.tracing import ToolTraceHandler, TraceRecorder


class _SpecialistDraft(BaseModel):
    """Saída estruturada produzida pelo subagente antes de anexar evidências reais."""

    status: TicketStatus
    summary: str = Field(description="Parecer objetivo baseado apenas nas políticas recuperadas.")
    gaps: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    internal_notes: str = Field(
        default="",
        description="Notas internas para síntese/auditoria; não exibidas ao cliente.",
    )


def _manual_review_result(route: RouteCall, recorder: TraceRecorder) -> SpecialistResult:
    """Rota padrão sem RAG para casos fora do escopo das 5 áreas obrigatórias."""
    recorder.emit(
        node=FALLBACK_AREA,
        title="Encaminhado para revisão manual (sem consulta RAG)",
        detail={"resumo": route.resumo, "duvidas_em_aberto": route.duvidas_em_aberto},
        phase="warning",
        kind="gap",
    )
    return SpecialistResult(
        area=FALLBACK_AREA,
        status="impedido",
        summary=(
            "Este chamado não se enquadra nas 5 áreas atendidas automaticamente "
            "(artigo proibido, devolução/ressarcimento, divergente, defeito ou entrega) "
            "e requer análise de uma equipe humana."
        ),
        evidences=[],
        gaps=route.duvidas_em_aberto
        or ["Caso fora do escopo automatizado; necessário parecer de revisão manual."],
        conflicts=[],
        next_steps=[
            "Encaminhar o ticket para a fila de revisão manual com o histórico completo.",
            "Confirmar com o cliente eventuais evidências ou informações complementares solicitadas pelo analista.",
        ],
        internal_notes=f"Motivo do classificador: {route.resumo}",
    )


def _format_specialist_context(ticket: TicketInput, route: RouteCall) -> str:
    payload = {
        "area_destino": route.area,
        "resumo_classificador": route.resumo,
        "dados_relevantes": route.dados_relevantes,
        "duvidas_em_aberto": route.duvidas_em_aberto,
        "contexto_chamado": {
            "produto": ticket.nome_produto,
            "categoria_produto": ticket.categoria_produto,
            "tipo_cliente": ticket.tipo_cliente,
            "tipo_vendedor": ticket.tipo_vendedor,
            "preco": ticket.preco,
            "data_compra": ticket.data_compra,
            "data_abertura": ticket.data_abertura,
            "texto_reclamacao": ticket.texto_reclamacao,
        },
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def run_specialist(
    route: RouteCall,
    ticket: TicketInput,
    llm: ChatOpenAI,
    retriever: Retriever,
    settings: Settings,
    recorder: TraceRecorder,
) -> SpecialistResult:
    """Executa o subagente correspondente à rota selecionada."""
    if route.area == FALLBACK_AREA:
        return _manual_review_result(route, recorder)

    node_name = f"specialist:{route.area}"
    recorder.emit(
        node=node_name,
        title=f"Iniciando especialista {route.area}",
        detail={"resumo": route.resumo},
        phase="running",
        kind="specialist",
    )

    collected: list[Evidence] = []
    seen_keys: set[tuple[str, str]] = set()
    seen_queries: set[str] = set()
    rag_calls = 0
    max_rag_calls = 3

    @tool
    def buscar_politicas(consulta: str) -> list[dict]:
        """Busca trechos vigentes nas políticas oficiais (respeita data_compra do chamado)."""
        nonlocal rag_calls
        normalized_query = " ".join(consulta.lower().split())

        if normalized_query in seen_queries:
            return [
                {
                    "aviso": (
                        "Esta consulta já foi realizada nesta execução. "
                        "Não repita a busca; finalize seu parecer com as evidências já coletadas "
                        "ou registre a lacuna em `gaps`."
                    )
                }
            ]
        if rag_calls >= max_rag_calls:
            return [
                {
                    "aviso": (
                        f"Limite de {max_rag_calls} consultas RAG atingido. "
                        "Finalize seu parecer imediatamente com as evidências já coletadas "
                        "e informe eventuais informações ausentes em `gaps`."
                    )
                }
            ]

        seen_queries.add(normalized_query)
        rag_calls += 1

        hits = retriever.search(
            consulta,
            top_k=settings.rag_top_k,
            min_score=settings.rag_min_score,
            reference_date=ticket.data_compra,
            publicos=["cliente", "revogada"],
            exclude_inactive_versions=True,
        )
        for ev in hits:
            key = (ev.doc_id, ev.section)
            if key not in seen_keys:
                seen_keys.add(key)
                collected.append(ev)

        recorder.emit(
            node=node_name,
            title=f"RAG retornou {len(hits)} trecho(s)",
            detail={
                "query": consulta,
                "reference_date": ticket.data_compra,
                "sources": [
                    {
                        "doc_id": ev.doc_id,
                        "section": ev.section,
                        "score": ev.score,
                        "vigente_na_compra": ev.vigente_na_compra,
                    }
                    for ev in hits
                ],
            },
            phase="done" if hits else "warning",
            kind="source",
        )
        return [ev.model_dump() for ev in hits]

    prompt = SPECIALIST_PROMPTS[route.area]
    agent = create_agent(
        model=llm,
        tools=[buscar_politicas],
        system_prompt=prompt,
        name=route.area,
        response_format=ToolStrategy(_SpecialistDraft),
    )

    result = agent.invoke(
        {"messages": [{"role": "user", "content": _format_specialist_context(ticket, route)}]},
        {
            "callbacks": [ToolTraceHandler(recorder, node=node_name)],
            "recursion_limit": 16,
        },
    )

    draft: _SpecialistDraft = result["structured_response"]
    gaps = list(draft.gaps)
    status = draft.status

    if not collected:
        gaps.append(
            "Nenhum trecho relevante foi encontrado na base oficial para esta consulta."
        )
        if status == "resolvido":
            status = "pendente_dados"

    specialist_result = SpecialistResult(
        area=route.area,
        status=status,
        summary=draft.summary,
        evidences=collected,
        gaps=gaps,
        conflicts=list(draft.conflicts),
        next_steps=list(draft.next_steps),
        internal_notes=draft.internal_notes,
    )

    recorder.emit(
        node=node_name,
        title=f"Especialista {route.area} concluiu ({specialist_result.status})",
        detail={
            "status": specialist_result.status,
            "evidences_count": len(collected),
            "gaps_count": len(specialist_result.gaps),
            "conflicts_count": len(specialist_result.conflicts),
        },
        phase="done",
        kind="specialist",
    )
    return specialist_result
