"""Filtros de vigência temporal, público e tipo de documento para o RAG."""
from __future__ import annotations

from datetime import date
from typing import Iterable

from src.rag.loader import DocumentChunk


def parse_iso_date(value: str | None) -> date | None:
    """Converte uma data YYYY-MM-DD (ou início de timestamp ISO) em date."""
    if not value:
        return None
    text = value.strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def parse_vigencia(vigencia: str | None) -> tuple[date | None, date | None]:
    """Interpreta intervalos 'inicio/fim' do manifest.json."""
    if not vigencia:
        return None, None
    parts = vigencia.strip().split("/", 1)
    start = parse_iso_date(parts[0])
    end = parse_iso_date(parts[1]) if len(parts) > 1 else None
    return start, end


def is_effective_on(vigencia: str | None, reference_date: str | None) -> bool | None:
    """Verifica se uma vigência cobre reference_date.

    Retorna None quando o documento não possui vigência declarada (ex.: ven-*,
    ins-*, blog-*) ou quando reference_date não foi informada.
    """
    ref = parse_iso_date(reference_date)
    start, end = parse_vigencia(vigencia)
    if ref is None or (start is None and end is None):
        return None
    if start is not None and ref < start:
        return False
    if end is not None and ref > end:
        return False
    return True


def matches_filters(
    chunk: DocumentChunk,
    *,
    reference_date: str | None = None,
    publicos: Iterable[str] | None = None,
    doc_types: Iterable[str] | None = None,
    exclude_inactive_versions: bool = True,
) -> tuple[bool, bool | None]:
    """Aplica filtros de metadados e retorna (mantem_chunk, vigente_na_compra)."""
    if publicos is not None and chunk.publico not in set(publicos):
        return False, None

    if doc_types is not None and chunk.doc_type not in set(doc_types):
        return False, None

    effective = is_effective_on(chunk.vigencia, reference_date)
    if exclude_inactive_versions and effective is False:
        return False, effective

    return True, effective
