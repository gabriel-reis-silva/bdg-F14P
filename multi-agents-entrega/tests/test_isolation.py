"""Testes de isolamento de sessão, dados proibidos e notas internas."""
from __future__ import annotations

import pathlib
import tempfile
import unittest
from pathlib import Path

from config.settings import FORBIDDEN_EVAL_COLUMNS
from src.schemas import TicketInput
from src.tracing import TraceRecorder


class TestIsolationAndSafety(unittest.TestCase):
    def test_ticket_input_blocks_eval_columns(self) -> None:
        for col in FORBIDDEN_EVAL_COLUMNS:
            with self.assertRaises(ValueError):
                TicketInput(texto_reclamacao="Teste", **{col: "valor_proibido"})

    def test_trace_files_are_isolated_per_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rec_a = TraceRecorder(Path(tmp), execution_id="exec-a", session_id="sess-a")
            rec_b = TraceRecorder(Path(tmp), execution_id="exec-b", session_id="sess-b")

            rec_a.emit("prepare", "Dado privado A", {"secret": "token-A"})
            rec_b.emit("prepare", "Dado privado B", {"secret": "token-B"})

            events_a = rec_a.load_events()
            events_b = rec_b.load_events()

            self.assertEqual(len(events_a), 1)
            self.assertEqual(len(events_b), 1)
            self.assertEqual(events_a[0]["session_id"], "sess-a")
            self.assertEqual(events_b[0]["session_id"], "sess-b")
            self.assertNotIn("token-B", str(events_a))
            self.assertNotIn("token-A", str(events_b))

    def test_src_never_reads_tickets_csv_or_forbidden_columns(self) -> None:
        src_dir = pathlib.Path(__file__).resolve().parent.parent / "src"
        for py_file in src_dir.rglob("*.py"):
            source = py_file.read_text(encoding="utf-8")
            self.assertNotIn("chamados-clientes.csv", source, f"Violação em {py_file}")
            for col in FORBIDDEN_EVAL_COLUMNS:
                self.assertNotIn(col, source, f"Violação ({col}) em {py_file}")


if __name__ == "__main__":
    unittest.main()
