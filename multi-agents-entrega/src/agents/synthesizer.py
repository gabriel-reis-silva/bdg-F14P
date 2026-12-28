"""Síntese da resposta final ao usuário separando dado interno de orientação externa."""
from __future__ import annotations

import json

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from config.settings import FALLBACK_AREA
from src.agents.prompts import SYNTHESIZER_PROMPT
from src.schemas import FinalResponse, SpecialistResult, TicketInput, TicketStatus
from src.tracing import TraceRecorder


class _SynthesisDraft(BaseModel):
    message: str = Field(description="Resposta clara e acionável ao cliente (sem notas internas).")
    next_steps: list[str] = Field(default_factory=list)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        text = item.strip()
        if text and text not in seen:
            seen.add(text)
            output.append(text)
    return output


def _collect_sources(results: list[SpecialistResult]) -> list[dict]:
    seen: set[tuple[str, str]] = set()
    sources: list[dict] = []
    for res in results:
        for ev in res.evidences:
            key = (ev.doc_id, ev.vigencia)
            if key not in seen:
                seen.add(key)
                sources.append(
                    {
                        "doc_id": ev.doc_id,
                        "titulo": ev.titulo,
                        "vigencia": ev.vigencia,
                        "vigente_na_compra": ev.vigente_na_compra,
                    }
                )
    return sources


def _aggregate_status(results: list[SpecialistResult]) -> TicketStatus:
    statuses = {r.area: r.status for r in results}
    if not statuses:
        return "erro"
    vals = set(statuses.values())
    if "erro" in vals:
        return "erro"
    if "impedido" in vals:
        return "impedido"
    if "pendente_dados" in vals:
        return "pendente_dados"
    if vals == {"fora_de_escopo"}:
        return "fora_de_escopo"
    return "resolvido"


def synthesize_response(
    ticket: TicketInput,
    results: list[SpecialistResult],
    llm: ChatOpenAI,
    recorder: TraceRecorder,
) -> FinalResponse:
    """Consolida os pareceres em FinalResponse (sem expor internal_notes)."""
    areas = [r.area for r in results]
    gaps = _dedupe([g for r in results for g in r.gaps])
    conflicts = _dedupe([c for r in results for c in r.conflicts])
    sources = _collect_sources(results)
    status = _aggregate_status(results)

    # Se apenas a rota de fallback revisao_manual foi acionada, retorna aviso padrão direto.
    if results and all(r.area == FALLBACK_AREA for r in results):
        next_steps = _dedupe([s for r in results for s in r.next_steps])
        message = (
            "Atenção: este chamado requer **revisão manual** por um analista humano. "
            "Ele não se enquadra automaticamente nas 5 áreas cobertas pelos agentes especializados "
            "(artigo proibido, devolução/ressarcimento, divergente, defeito ou entrega)."
        )
        recorder.emit(
            node="synthesizer",
            title="Resposta padrão de revisão manual emitida",
            detail={"status": status, "areas": areas},
            phase="done",
            kind="synthesis",
        )
        return FinalResponse(
            execution_id=recorder.execution_id,
            session_id=recorder.session_id,
            status=status,
            areas_consulted=areas,
            message=message,
            next_steps=next_steps,
            gaps=gaps,
            conflicts=conflicts,
            sources=sources,
            trace_file=str(recorder.file_path),
        )

    recorder.emit(
        node="synthesizer",
        title="Consolidando resposta final ao usuário",
        phase="running",
        kind="synthesis",
    )

    # Isolamento: internal_notes NÃO é enviado ao prompt voltado ao cliente.
    public_opinions = [
        {
            "area": r.area,
            "status": r.status,
            "parecer": r.summary,
            "lacunas": r.gaps,
            "conflitos": r.conflicts,
            "proximos_passos_sugeridos": r.next_steps,
            "fontes": [
                {"doc_id": ev.doc_id, "titulo": ev.titulo, "vigencia": ev.vigencia}
                for ev in r.evidences
            ],
        }
        for r in results
    ]

    payload = {
        "status_consolidado": status,
        "resumo_chamado": ticket.texto_reclamacao,
        "pareceres": public_opinions,
    }
    structured_llm = llm.with_structured_output(_SynthesisDraft)
    draft: _SynthesisDraft = structured_llm.invoke(
        [
            SystemMessage(content=SYNTHESIZER_PROMPT),
            HumanMessage(content=json.dumps(payload, ensure_ascii=False, indent=2)),
        ]
    )

    next_steps = _dedupe(
        list(draft.next_steps) + [s for r in results for s in r.next_steps]
    )

    final = FinalResponse(
        execution_id=recorder.execution_id,
        session_id=recorder.session_id,
        status=status,
        areas_consulted=areas,
        message=draft.message,
        next_steps=next_steps,
        gaps=gaps,
        conflicts=conflicts,
        sources=sources,
        trace_file=str(recorder.file_path),
    )
    recorder.emit(
        node="synthesizer",
        title=f"Resposta final gerada ({final.status})",
        detail={
            "status": final.status,
            "areas_consulted": final.areas_consulted,
            "sources_count": len(final.sources),
            "gaps_count": len(final.gaps),
            "conflicts_count": len(final.conflicts),
        },
        phase="done",
        kind="synthesis",
    )
    return final
