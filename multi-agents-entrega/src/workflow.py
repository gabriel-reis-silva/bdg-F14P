"""Grafo LangGraph do sistema multiagente com RAG e rastreio auditável."""
from __future__ import annotations

from typing import TypedDict

from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph

from config.settings import Settings
from src.agents.classifier import classify_ticket
from src.agents.specialists import run_specialist
from src.agents.synthesizer import synthesize_response
from src.rag.retriever import Retriever
from src.schemas import FinalResponse, RouteCall, SpecialistResult, TicketInput
from src.tracing import TraceRecorder


class WorkflowState(TypedDict, total=False):
    ticket: TicketInput
    routes: list[RouteCall]
    specialist_results: list[SpecialistResult]
    final_response: FinalResponse


def build_workflow(
    *,
    llm: ChatOpenAI,
    retriever: Retriever,
    settings: Settings,
    recorder: TraceRecorder,
):
    """Monta e compila o grafo START -> prepare -> classify -> dispatch -> synthesize -> END."""

    def prepare(state: WorkflowState) -> dict:
        ticket = state["ticket"]
        recorder.emit(
            node="prepare",
            title="Contexto inicial isolado",
            detail={
                "settings": settings.public_snapshot(),
                "id_reclamacao": ticket.id_reclamacao,
                "data_compra": ticket.data_compra,
                "data_abertura": ticket.data_abertura,
            },
            phase="done",
            kind="system",
        )
        return {}

    def classify(state: WorkflowState) -> dict:
        routes = classify_ticket(state["ticket"], llm, recorder)
        return {"routes": routes}

    def dispatch(state: WorkflowState) -> dict:
        ticket = state["ticket"]
        results: list[SpecialistResult] = []
        for route in state.get("routes", []):
            try:
                res = run_specialist(
                    route=route,
                    ticket=ticket,
                    llm=llm,
                    retriever=retriever,
                    settings=settings,
                    recorder=recorder,
                )
            except Exception as exc:
                recorder.emit(
                    node=f"specialist:{route.area}",
                    title=f"Falha ao executar {route.area}",
                    detail={"error_type": type(exc).__name__, "error": str(exc)},
                    phase="error",
                    kind="gap",
                )
                res = SpecialistResult(
                    area=route.area,
                    status="erro",
                    summary=f"Não foi possível concluir a análise automática da área {route.area}.",
                    gaps=["Falha técnica temporária durante a análise automática desta área."],
                    next_steps=["Tentar novamente ou encaminhar o chamado para revisão manual."],
                    internal_notes=f"{type(exc).__name__}: {exc}",
                )
            results.append(res)
        return {"specialist_results": results}

    def synthesize(state: WorkflowState) -> dict:
        final = synthesize_response(
            ticket=state["ticket"],
            results=state.get("specialist_results", []),
            llm=llm,
            recorder=recorder,
        )
        return {"final_response": final}

    graph = StateGraph(WorkflowState)
    graph.add_node("prepare", prepare)
    graph.add_node("classify", classify)
    graph.add_node("dispatch", dispatch)
    graph.add_node("synthesize", synthesize)

    graph.add_edge(START, "prepare")
    graph.add_edge("prepare", "classify")
    graph.add_edge("classify", "dispatch")
    graph.add_edge("dispatch", "synthesize")
    graph.add_edge("synthesize", END)

    return graph.compile()
