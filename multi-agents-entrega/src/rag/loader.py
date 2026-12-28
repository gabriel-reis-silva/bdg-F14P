"""Carregamento e chunking por seção Markdown dos documentos + manifest.json."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from config.settings import DOCS_DIR, MANIFEST_PATH

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


@dataclass(frozen=True)
class DocumentChunk:
    """Seção indexável de um documento da base de conhecimento."""

    chunk_id: str
    doc_id: str
    doc_type: str
    titulo: str
    publico: str
    vigencia: str
    section: str
    content: str

    @property
    def searchable_text(self) -> str:
        """Texto usado na vetorização, preservando título e seção."""
        parts = [self.titulo, self.section, self.content]
        return "\n".join(part for part in parts if part.strip())


def load_manifest(manifest_path: Path = MANIFEST_PATH) -> dict[str, dict]:
    """Lê o manifest.json com metadados (titulo, publico, vigencia)."""
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("manifest.json deve conter um objeto mapeando doc_id -> metadados.")
    return raw


def split_markdown_sections(text: str, doc_title: str = "") -> list[tuple[str, str]]:
    """Divide um texto Markdown em pares (seção, conteúdo) usando headings (#)."""
    sections: list[tuple[str, str]] = []
    heading_stack: list[tuple[int, str]] = []
    buffer: list[str] = []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        buffer.clear()
        if not body:
            return
        section_label = " > ".join(title for _, title in heading_stack) or doc_title
        sections.append((section_label, body))

    for line in text.splitlines():
        match = _HEADING_RE.match(line.strip())
        if match:
            flush()
            level = len(match.group(1))
            title = match.group(2).strip()
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, title))
        else:
            buffer.append(line)

    flush()
    return sections


def load_chunks(
    docs_dir: Path = DOCS_DIR,
    manifest_path: Path = MANIFEST_PATH,
) -> list[DocumentChunk]:
    """Carrega todos os .md listados no manifest e retorna chunks por seção."""
    manifest = load_manifest(manifest_path)
    chunks: list[DocumentChunk] = []

    for doc_id in sorted(manifest.keys()):
        md_path = docs_dir / f"{doc_id}.md"
        if not md_path.exists():
            raise FileNotFoundError(f"Documento listado no manifest não encontrado: {md_path}")

        meta = manifest[doc_id]
        titulo = str(meta.get("titulo") or doc_id).strip()
        publico = str(meta.get("publico") or "").strip()
        vigencia = str(meta.get("vigencia") or "").strip()
        doc_type = doc_id.split("-", 1)[0]

        raw_text = md_path.read_text(encoding="utf-8")
        sections = split_markdown_sections(raw_text, doc_title=titulo)

        for idx, (section, content) in enumerate(sections, start=1):
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{doc_id}::s{idx:03d}",
                    doc_id=doc_id,
                    doc_type=doc_type,
                    titulo=titulo,
                    publico=publico,
                    vigencia=vigencia,
                    section=section,
                    content=content,
                )
            )

    return chunks
