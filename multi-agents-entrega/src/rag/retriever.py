"""Recuperador RAG local (TF-IDF + cosine similarity) sobre os 44 documentos."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Iterable, Protocol

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from config.settings import DOCS_DIR, MANIFEST_PATH, load_settings
from src.rag.filters import matches_filters
from src.rag.loader import DocumentChunk, load_chunks
from src.schemas import Evidence


class Retriever(Protocol):
    """Interface plugável para permitir troca futura por embeddings ou busca híbrida."""

    def search(
        self,
        query: str,
        *,
        top_k: int = 4,
        min_score: float = 0.05,
        reference_date: str | None = None,
        publicos: Iterable[str] | None = None,
        doc_types: Iterable[str] | None = None,
        exclude_inactive_versions: bool = True,
    ) -> list[Evidence]:
        ...


class TfidfRetriever:
    """Baseline TF-IDF + cosine similarity com suporte a vigência temporal."""

    def __init__(self, chunks: list[DocumentChunk]) -> None:
        if not chunks:
            raise ValueError("A lista de chunks não pode estar vazia.")
        self.chunks = chunks
        self._vectorizer = TfidfVectorizer(
            strip_accents="unicode",
            ngram_range=(1, 2),
            sublinear_tf=True,
        )
        self._matrix = self._vectorizer.fit_transform(
            [chunk.searchable_text for chunk in chunks]
        )

    @classmethod
    def from_paths(
        cls,
        docs_dir: Path = DOCS_DIR,
        manifest_path: Path = MANIFEST_PATH,
    ) -> TfidfRetriever:
        return cls(load_chunks(docs_dir=docs_dir, manifest_path=manifest_path))

    def search(
        self,
        query: str,
        *,
        top_k: int = 4,
        min_score: float = 0.05,
        reference_date: str | None = None,
        publicos: Iterable[str] | None = None,
        doc_types: Iterable[str] | None = None,
        exclude_inactive_versions: bool = True,
    ) -> list[Evidence]:
        """Busca seções relevantes respeitando filtros de vigência, público e tipo."""
        if not query or not query.strip() or top_k <= 0:
            return []

        query_vec = self._vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self._matrix)[0]

        publicos_set = set(publicos) if publicos is not None else None
        doc_types_set = set(doc_types) if doc_types is not None else None

        results: list[Evidence] = []
        for idx in scores.argsort()[::-1]:
            score = float(scores[idx])
            if score < min_score:
                break

            chunk = self.chunks[idx]
            keep, effective = matches_filters(
                chunk,
                reference_date=reference_date,
                publicos=publicos_set,
                doc_types=doc_types_set,
                exclude_inactive_versions=exclude_inactive_versions,
            )
            if not keep:
                continue

            results.append(
                Evidence(
                    doc_id=chunk.doc_id,
                    titulo=chunk.titulo,
                    section=chunk.section,
                    content=chunk.content,
                    score=round(score, 4),
                    publico=chunk.publico,
                    vigencia=chunk.vigencia,
                    vigente_na_compra=effective,
                )
            )
            if len(results) >= top_k:
                break

        return results


@lru_cache(maxsize=1)
def get_default_retriever() -> TfidfRetriever:
    """Instância compartilhada em memória do recuperador padrão."""
    settings = load_settings()
    return TfidfRetriever.from_paths(
        docs_dir=settings.docs_dir,
        manifest_path=settings.manifest_path,
    )
