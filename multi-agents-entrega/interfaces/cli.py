"""Interface de terminal (CLI) para testar o sistema multiagente com RAG.

Modos de uso (a partir de multi-agents-entrega/):
    python -m interfaces.cli
    python -m interfaces.cli --texto "Meu pedido atrasou" --data-compra 2026-07-10
    python -m interfaces.cli --ticket-id R00159 --trace
"""
from __future__ import annotations

import argparse
import csv
import sys

from config.settings import FORBIDDEN_EVAL_COLUMNS, TICKETS_CSV_PATH
from src.schemas import FinalResponse, TicketInput, TraceEvent
from src.service import run_ticket


def _print_trace_event(event: TraceEvent) -> None:
    print(f"  [trace] [{event.node}] ({event.kind}/{event.phase}) {event.title}")


def _print_response(resp: FinalResponse) -> None:
    print("\n" + "=" * 72)
    print(f"Status:            {resp.status}")
    print(f"Áreas consultadas: {', '.join(resp.areas_consulted) or 'nenhuma'}")
    print("=" * 72)
    print("\nResposta ao cliente:")
    print(resp.message)

    if resp.next_steps:
        print("\nPróximos passos:")
        for step in resp.next_steps:
            print(f"  - {step}")

    if resp.gaps:
        print("\nLacunas / informações pendentes:")
        for gap in resp.gaps:
            print(f"  - {gap}")

    if resp.conflicts:
        print("\nConflitos identificados:")
        for conflict in resp.conflicts:
            print(f"  - {conflict}")

    if resp.sources:
        print("\nFontes consultadas (RAG):")
        for src in resp.sources:
            vig = src.get("vigencia") or "sem vigência declarada"
            print(f"  - {src['doc_id']} | {src['titulo']} (vigência: {vig})")

    print(f"\nTrace salvo em: {resp.trace_file}")
    print("=" * 72 + "\n")


def _load_ticket_from_csv(ticket_id: str) -> TicketInput:
    """Carrega um chamado pelo ID removendo estritamente colunas de gabarito."""
    with TICKETS_CSV_PATH.open(encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle, delimiter=";")
        for row in reader:
            if (row.get("id_reclamacao") or "").strip().upper() == ticket_id.strip().upper():
                clean = {
                    k: v
                    for k, v in row.items()
                    if k not in FORBIDDEN_EVAL_COLUMNS and k != "classe"
                }
                return TicketInput(**clean)
    raise ValueError(f"Chamado '{ticket_id}' não encontrado em {TICKETS_CSV_PATH}.")


def _run_once(
    ticket: TicketInput,
    *,
    show_trace: bool,
    as_json: bool,
    session_id: str | None = None,
) -> None:
    listener = _print_trace_event if (show_trace and not as_json) else None
    resp = run_ticket(ticket, session_id=session_id, listener=listener)
    if as_json:
        print(resp.model_dump_json(indent=2))
    else:
        _print_response(resp)


def _interactive_loop(*, show_trace: bool) -> int:
    print("Sistema Multiagente com RAG — Modo Interativo (CLI)")
    print("Digite 'sair' na reclamação para encerrar.\n")
    while True:
        try:
            texto = input("Reclamação do cliente: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nEncerrando.")
            return 0

        if not texto:
            print("Informe uma descrição não vazia.\n")
            continue
        if texto.lower() in {"sair", "exit", "quit"}:
            print("Encerrando.")
            return 0

        data_compra = input("Data da compra (YYYY-MM-DD, opcional): ").strip() or None
        produto = input("Produto (opcional): ").strip() or None
        categoria = input("Categoria do produto (opcional): ").strip() or None

        ticket = TicketInput(
            texto_reclamacao=texto,
            data_compra=data_compra,
            nome_produto=produto,
            categoria_produto=categoria,
        )
        print("\nProcessando chamado...")
        _run_once(ticket, show_trace=show_trace, as_json=False)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CLI para testar o sistema multiagente de atendimento com RAG."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--texto",
        help="Texto da reclamação para execução única.",
    )
    group.add_argument(
        "--ticket-id",
        help="ID de um chamado em data/chamados-clientes.csv (ex.: R00159).",
    )
    parser.add_argument(
        "--data-compra",
        help="Data da compra no formato YYYY-MM-DD (usada para vigência das políticas).",
    )
    parser.add_argument("--produto", help="Nome do produto (opcional).")
    parser.add_argument("--categoria", help="Categoria do produto (opcional).")
    parser.add_argument(
        "--trace",
        action="store_true",
        help="Exibe os eventos de trace em tempo real durante a execução.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Imprime a resposta final em JSON estruturado (apenas modo não interativo).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.ticket_id:
        try:
            ticket = _load_ticket_from_csv(args.ticket_id)
        except ValueError as exc:
            print(f"ERRO: {exc}", file=sys.stderr)
            return 1
        _run_once(ticket, show_trace=args.trace, as_json=args.json)
        return 0

    if args.texto:
        ticket = TicketInput(
            texto_reclamacao=args.texto,
            data_compra=args.data_compra,
            nome_produto=args.produto,
            categoria_produto=args.categoria,
        )
        _run_once(ticket, show_trace=args.trace, as_json=args.json)
        return 0

    return _interactive_loop(show_trace=args.trace)


if __name__ == "__main__":
    sys.exit(main())
