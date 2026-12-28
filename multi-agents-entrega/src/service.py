"""Fachada única de execução do sistema (consumida por CLI ou futura Web UI)."""
from __future__ import annotations

from config.settings import Settings, load_settings
from src.agents.llm import build_llm
from src.rag.retriever import Retriever, get_default_retriever
from src.schemas import FinalResponse, TicketInput
from src.tracing import EventListener, TraceRecorder
from src.workflow import build_workflow


def run_ticket(
    ticket: TicketInput,
    *,
    settings: Settings | None = None,
    retriever: Retriever | None = None,
    session_id: str | None = None,
    listener: EventListener | None = None,
) -> FinalResponse:
    """Executa o fluxo completo para um TicketInput e retorna FinalResponse."""
    cfg = settings or load_settings()
    rag = retriever or get_default_retriever()
    llm = build_llm(cfg)
    recorder = TraceRecorder(
        trace_dir=cfg.trace_dir,
        session_id=session_id,
        listener=listener,
    )

    workflow = build_workflow(
        llm=llm,
        retriever=rag,
        settings=cfg,
        recorder=recorder,
    )
    final_state = workflow.invoke({"ticket": ticket})
    return final_state["final_response"]
