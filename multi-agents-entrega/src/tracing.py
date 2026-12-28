"""Rastreio (trace) auditável em JSONL por execução e callback para ferramentas LangChain."""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Callable

from langchain_core.callbacks import BaseCallbackHandler

from src.schemas import TraceEvent, TraceKind, TracePhase

EventListener = Callable[[TraceEvent], None]


def new_execution_id(prefix: str = "exec") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


class TraceRecorder:
    """Registra eventos de auditoria em memória e persiste em runtime/traces/<id>.jsonl."""

    def __init__(
        self,
        trace_dir: Path,
        execution_id: str | None = None,
        session_id: str | None = None,
        listener: EventListener | None = None,
    ) -> None:
        self.trace_dir = Path(trace_dir)
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.execution_id = execution_id or new_execution_id()
        self.session_id = session_id or new_execution_id("sess")
        self.listener = listener
        self.events: list[TraceEvent] = []
        self.file_path = self.trace_dir / f"{self.execution_id}.jsonl"

    def emit(
        self,
        node: str,
        title: str,
        detail: dict[str, Any] | None = None,
        phase: TracePhase = "done",
        kind: TraceKind = "node",
    ) -> TraceEvent:
        """Cria, persiste em disco e notifica um evento de trace."""
        event = TraceEvent(
            execution_id=self.execution_id,
            session_id=self.session_id,
            node=node,
            kind=kind,
            phase=phase,
            title=title,
            detail=detail or {},
        )
        self.events.append(event)
        with self.file_path.open("a", encoding="utf-8") as handle:
            handle.write(event.model_dump_json() + "\n")
        if self.listener is not None:
            self.listener(event)
        return event

    def load_events(self) -> list[dict[str, Any]]:
        """Lê os eventos persistidos no arquivo JSONL desta execução."""
        if not self.file_path.exists():
            return []
        lines = self.file_path.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]


class ToolTraceHandler(BaseCallbackHandler):
    """Callback LangChain inspirado em Aula_07/workflow.py para auditar tool calls."""

    def __init__(self, recorder: TraceRecorder, node: str) -> None:
        self.recorder = recorder
        self.node = node
        self._tool_names: dict[Any, str] = {}

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: Any,
        **kwargs: Any,
    ) -> None:
        name = (serialized or {}).get("name", "ferramenta")
        self._tool_names[run_id] = name
        self.recorder.emit(
            node=self.node,
            title=f"Chamando {name}",
            detail={"tool": name, "input": input_str},
            phase="running",
            kind="tool",
        )

    def on_tool_end(self, output: Any, *, run_id: Any, **kwargs: Any) -> None:
        name = self._tool_names.pop(run_id, "ferramenta")
        content = getattr(output, "content", str(output))
        self.recorder.emit(
            node=self.node,
            title=f"Retorno de {name}",
            detail={"tool": name, "output": content},
            phase="done",
            kind="tool",
        )

    def on_tool_error(self, error: BaseException, *, run_id: Any, **kwargs: Any) -> None:
        name = self._tool_names.pop(run_id, "ferramenta")
        self.recorder.emit(
            node=self.node,
            title=f"Erro em {name}",
            detail={"tool": name, "error": str(error)},
            phase="error",
            kind="tool",
        )
