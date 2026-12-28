"""Testes unitários offline da camada RAG (loader, filters e retriever)."""
from __future__ import annotations

import pathlib
import unittest

from config.settings import FORBIDDEN_EVAL_COLUMNS
from src.rag.filters import is_effective_on
from src.rag.loader import load_chunks, load_manifest
from src.rag.retriever import get_default_retriever


class TestRagLayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = load_manifest()
        cls.chunks = load_chunks()
        cls.retriever = get_default_retriever()

    def test_loads_all_44_documents_and_non_empty_chunks(self) -> None:
        doc_ids = {c.doc_id for c in self.chunks}
        self.assertEqual(len(self.manifest), 44)
        self.assertEqual(doc_ids, set(self.manifest.keys()))
        self.assertGreater(len(self.chunks), 100)
        for chunk in self.chunks:
            self.assertTrue(chunk.content.strip())
            self.assertTrue(chunk.titulo.strip())

    def test_temporal_vigencia_rules(self) -> None:
        # rev-dev-v2 vigente em jan-jun/2026
        self.assertTrue(is_effective_on("2026-01-01/2026-06-30", "2026-03-15"))
        self.assertFalse(is_effective_on("2026-01-01/2026-06-30", "2026-07-01"))
        # pol-dev-03 vigente a partir de jul/2026
        self.assertFalse(is_effective_on("2026-07-01/9999-12-31", "2026-06-30"))
        self.assertTrue(is_effective_on("2026-07-01/9999-12-31", "2026-07-01"))
        # vigencia aberta e vigencia vazia
        self.assertTrue(is_effective_on("2026-01-01/", "2026-12-01"))
        self.assertIsNone(is_effective_on("", "2026-05-01"))
        self.assertIsNone(is_effective_on("2026-01-01/", None))

    def test_retrieval_respects_purchase_date_version(self) -> None:
        query = "prazo devolucao arrependimento ressarcimento POL DEV 03"
        old_hits = self.retriever.search(
            query,
            top_k=5,
            min_score=0.05,
            reference_date="2026-03-15",
            publicos=["cliente", "revogada"],
        )
        new_hits = self.retriever.search(
            query,
            top_k=5,
            min_score=0.05,
            reference_date="2026-08-15",
            publicos=["cliente", "revogada"],
        )

        old_docs = {h.doc_id for h in old_hits}
        new_docs = {h.doc_id for h in new_hits}

        self.assertIn("rev-dev-v2", old_docs)
        self.assertNotIn("pol-dev-03", old_docs)
        self.assertIn("pol-dev-03", new_docs)
        self.assertNotIn("rev-dev-v2", new_docs)

    def test_abstention_on_unrelated_query(self) -> None:
        hits = self.retriever.search(
            "xyzzyx qwertyuiop abracadabra 999999",
            top_k=4,
            min_score=0.05,
        )
        self.assertEqual(hits, [])

    def test_rag_code_never_references_forbidden_columns(self) -> None:
        rag_dir = pathlib.Path(__file__).resolve().parent.parent / "src" / "rag"
        for py_file in rag_dir.glob("*.py"):
            source = py_file.read_text(encoding="utf-8")
            self.assertNotIn("chamados-clientes.csv", source)
            for col in FORBIDDEN_EVAL_COLUMNS:
                self.assertNotIn(col, source)


if __name__ == "__main__":
    unittest.main()
