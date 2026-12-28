"""Testes unitários offline do núcleo multiagente (sem chamar a API da OpenAI)."""
from __future__ import annotations

import pathlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from config.settings import BUSINESS_AREAS, FALLBACK_AREA, FORBIDDEN_EVAL_COLUMNS, load_settings
from src.agents.classifier import _build_routing_tools
from src.agents.specialists import run_specialist
from src.agents.synthesizer import synthesize_response
from src.schemas import RouteCall, SpecialistResult, TicketInput
from src.tracing import TraceRecorder


class TestAgentsOffline(unittest.TestCase):
    def test_classifier_exposes_five_areas_plus_manual_review(self) -> None:
        tools, mapping = _build_routing_tools()
        self.assertEqual(len(tools), 6)
        self.assertEqual(set(mapping.values()), set(BUSINESS_AREAS) | {FALLBACK_AREA})

    def test_manual_review_skips_rag_and_returns_default_notice(self) -> None:
        ticket = TicketInput(texto_reclamacao="Suspeita de produto falsificado.")
        route = RouteCall(
            area=FALLBACK_AREA,
            resumo="Possível falsificação fora das 5 áreas.",
            duvidas_em_aberto=["Confirmar número do pedido."],
        )
        fake_retriever = MagicMock()
        fake_llm = MagicMock()

        with tempfile.TemporaryDirectory() as tmp:
            rec = TraceRecorder(Path(tmp), execution_id="exec-rm", session_id="sess-rm")
            res = run_specialist(
                route=route,
                ticket=ticket,
                llm=fake_llm,
                retriever=fake_retriever,
                settings=load_settings(),
                recorder=rec,
            )
            fake_retriever.search.assert_not_called()
            fake_llm.assert_not_called()
            self.assertEqual(res.area, FALLBACK_AREA)
            self.assertEqual(res.status, "impedido")
            self.assertEqual(res.evidences, [])

            final = synthesize_response(ticket, [res], fake_llm, rec)
            self.assertEqual(final.areas_consulted, [FALLBACK_AREA])
            self.assertIn("revisão manual", final.message.lower())
            self.assertNotIn("Motivo do classificador", final.message)

    def test_agents_code_never_references_forbidden_columns(self) -> None:
        agents_dir = pathlib.Path(__file__).resolve().parent.parent / "src" / "agents"
        for py_file in agents_dir.glob("*.py"):
            source = py_file.read_text(encoding="utf-8")
            self.assertNotIn("chamados-clientes.csv", source)
            for col in FORBIDDEN_EVAL_COLUMNS:
                self.assertNotIn(col, source)


if __name__ == "__main__":
    unittest.main()
