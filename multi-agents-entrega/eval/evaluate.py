"""Avaliador do sistema multiagente e do RAG (único módulo autorizado a ler gabarito).

Modos de uso (a partir de multi-agents-entrega/):
    python -m eval.evaluate --mode rag
    python -m eval.evaluate --mode e2e --limit 7 --output runtime/eval_e2e.json
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

from config.settings import FORBIDDEN_EVAL_COLUMNS, RUNTIME_DIR, TICKETS_CSV_PATH, load_settings
from src.rag.retriever import get_default_retriever
from src.schemas import TicketInput
from src.service import run_ticket

# Mapeamento dos códigos legíveis de documento_referencia para doc_id do manifest.json.
REF_CODE_TO_DOC_ID: dict[str, str] = {
    "POL ATD 01": "pol-atd-01",
    "POL DEV 03 versão 3": "pol-dev-03",
    "POL DEV 03 versão 2": "rev-dev-v2",
    "POL ENT 02": "pol-ent-02",
    "POL CLU 01": "pol-clu-01",
    "POL PRO 05": "pol-pro-05",
    "POL AUT 02": "pol-aut-02",
    "POL DIS 04": "pol-dis-04",
    "POL GAR 01": "pol-gar-01",
}

# Áreas aceitas por classe real do CSV (decisão do projeto).
EXPECTED_ROUTES_BY_CLASS: dict[str, set[str]] = {
    "artigo_proibido": {"artigo_proibido"},
    "devolucao_ressarcimento": {"devolucao_ressarcimento"},
    "divergente_defeito": {"divergente", "defeito"},
    "entrega": {"entrega"},
    "falsificado": {"revisao_manual"},
    "fraude_vendedor": {"revisao_manual"},
    "outros": {"revisao_manual"},
}


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"[#*`_>|]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _parse_expected_docs(raw_ref: str) -> set[str]:
    if not raw_ref or not raw_ref.strip():
        return set()
    docs: set[str] = set()
    for part in raw_ref.split("|"):
        code = part.strip()
        if code in REF_CODE_TO_DOC_ID:
            docs.add(REF_CODE_TO_DOC_ID[code])
    return docs


def _excerpt_match(expected_excerpt: str, retrieved_texts: list[str]) -> bool:
    norm_exp = _normalize_text(expected_excerpt)
    if not norm_exp:
        return False
    combined = " ".join(_normalize_text(t) for t in retrieved_texts)
    # Verifica trecho completo ou fragmentos separados por '|' / frases longas
    if norm_exp in combined:
        return True
    fragments = [f.strip() for f in _normalize_text(expected_excerpt).split(".") if len(f.strip()) >= 25]
    if not fragments:
        return False
    hits = sum(1 for frag in fragments if frag in combined)
    return hits / len(fragments) >= 0.5


def _load_rows(csv_path: Path = TICKETS_CSV_PATH) -> list[dict[str, str]]:
    with csv_path.open(encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def _stratified_sample(rows: list[dict[str, str]], limit: int) -> list[dict[str, str]]:
    by_class: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_class.setdefault(row.get("classe", ""), []).append(row)

    selected: list[dict[str, str]] = []
    idx = 0
    classes = sorted(by_class.keys())
    while len(selected) < limit:
        added = False
        for cls in classes:
            bucket = by_class[cls]
            if idx < len(bucket) and len(selected) < limit:
                selected.append(bucket[idx])
                added = True
        if not added:
            break
        idx += 1
    return selected


def eval_rag(top_k: int = 6, min_score: float = 0.05) -> dict:
    """Avaliação 100% offline da camada RAG nos 200 chamados."""
    rows = _load_rows()
    retriever = get_default_retriever()

    hit_any = 0
    hit_all = 0
    excerpt_hits = 0
    with_ref = 0
    abstention_ok = 0
    abstention_total = 0
    per_class: dict[str, dict[str, int]] = {}

    for row in rows:
        cls = row.get("classe", "")
        expected_docs = _parse_expected_docs(row.get("documento_referencia", ""))
        query = " ".join(
            [
                row.get("categoria_informada_cliente", ""),
                row.get("nome_produto", ""),
                row.get("categoria_produto", ""),
                row.get("texto_reclamacao", ""),
            ]
        )
        results = retriever.search(
            query,
            top_k=top_k,
            min_score=min_score,
            reference_date=row.get("data_compra"),
            publicos=["cliente", "revogada"],
            exclude_inactive_versions=True,
        )
        found_docs = {ev.doc_id for ev in results}
        found_texts = [ev.content for ev in results]

        bucket = per_class.setdefault(cls, {"total": 0, "hit_any": 0, "hit_all": 0})
        bucket["total"] += 1

        if not expected_docs:
            abstention_total += 1
            if not results:
                abstention_ok += 1
            continue

        with_ref += 1
        if expected_docs & found_docs:
            hit_any += 1
            bucket["hit_any"] += 1
        if expected_docs.issubset(found_docs):
            hit_all += 1
            bucket["hit_all"] += 1
        if _excerpt_match(row.get("trecho_referencia", ""), found_texts):
            excerpt_hits += 1

    return {
        "mode": "rag",
        "top_k": top_k,
        "min_score": min_score,
        "tickets_total": len(rows),
        "tickets_with_reference": with_ref,
        "hit_any": f"{hit_any}/{with_ref} ({hit_any / with_ref:.1%})",
        "hit_all": f"{hit_all}/{with_ref} ({hit_all / with_ref:.1%})",
        "excerpt_hit": f"{excerpt_hits}/{with_ref} ({excerpt_hits / with_ref:.1%})",
        "strict_abstention_on_outros": f"{abstention_ok}/{abstention_total}",
        "per_class": per_class,
    }


def eval_e2e(limit: int = 7) -> dict:
    """Avaliação ponta a ponta (LLM + function calling + RAG + síntese)."""
    rows = _stratified_sample(_load_rows(), limit=limit)
    settings = load_settings()

    route_hits = 0
    doc_hits = 0
    doc_total = 0
    errors = 0
    status_counter: Counter[str] = Counter()
    latencies: list[float] = []
    details: list[dict] = []

    for row in rows:
        cls = row.get("classe", "")
        rec_id = row.get("id_reclamacao", "")
        expected_docs = _parse_expected_docs(row.get("documento_referencia", ""))
        expected_routes = EXPECTED_ROUTES_BY_CLASS.get(cls, set())

        # Remove estritamente gabarito e classe antes de enviar ao sistema
        clean = {
            k: v
            for k, v in row.items()
            if k not in FORBIDDEN_EVAL_COLUMNS and k != "classe"
        }
        ticket = TicketInput(**clean)

        t0 = time.perf_counter()
        resp = run_ticket(ticket, settings=settings)
        elapsed_ms = round((time.perf_counter() - t0) * 1000)
        latencies.append(elapsed_ms)

        found_routes = set(resp.areas_consulted)
        found_docs = {s["doc_id"] for s in resp.sources}
        route_ok = bool(expected_routes & found_routes)
        if route_ok:
            route_hits += 1

        doc_ok = None
        if expected_docs:
            doc_total += 1
            doc_ok = bool(expected_docs & found_docs)
            if doc_ok:
                doc_hits += 1

        if resp.status == "erro":
            errors += 1
        status_counter[resp.status] += 1

        details.append(
            {
                "id_reclamacao": rec_id,
                "classe_real": cls,
                "expected_routes": sorted(expected_routes),
                "areas_consulted": resp.areas_consulted,
                "route_ok": route_ok,
                "expected_docs": sorted(expected_docs),
                "found_docs": sorted(found_docs),
                "doc_ok": doc_ok,
                "status": resp.status,
                "latency_ms": elapsed_ms,
                "gaps_count": len(resp.gaps),
                "conflicts_count": len(resp.conflicts),
                "trace_file": resp.trace_file,
            }
        )

    avg_latency = round(sum(latencies) / len(latencies)) if latencies else 0
    return {
        "mode": "e2e",
        "model": settings.openai_model,
        "sample_size": len(rows),
        "route_accuracy": f"{route_hits}/{len(rows)} ({route_hits / len(rows):.1%})",
        "doc_hit_any": f"{doc_hits}/{doc_total} ({doc_hits / doc_total:.1%})" if doc_total else "n/a",
        "errors": errors,
        "status_distribution": dict(status_counter),
        "avg_latency_ms": avg_latency,
        "details": details,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Avaliação RAG (offline) e E2E (LLM).")
    parser.add_argument("--mode", choices=["rag", "e2e"], default="rag")
    parser.add_argument("--top-k", type=int, default=6)
    parser.add_argument("--min-score", type=float, default=0.05)
    parser.add_argument("--limit", type=int, default=7, help="Número de chamados no modo e2e.")
    parser.add_argument("--output", type=Path, default=None, help="Caminho opcional para salvar JSON.")
    args = parser.parse_args(argv)

    report = eval_rag(top_k=args.top_k, min_score=args.min_score) if args.mode == "rag" else eval_e2e(limit=args.limit)
    output_text = json.dumps(report, ensure_ascii=False, indent=2)
    print(output_text)

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output_text, encoding="utf-8")
    elif args.mode == "e2e":
        default_out = RUNTIME_DIR / "eval_e2e.json"
        default_out.parent.mkdir(parents=True, exist_ok=True)
        default_out.write_text(output_text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
