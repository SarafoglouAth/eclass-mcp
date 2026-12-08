"""Extract readable text from downloaded course files."""

from __future__ import annotations

import zipfile
from pathlib import Path


def _pdf(path: Path, start: int, end: int | None) -> tuple[str, int]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    total = len(reader.pages)
    end = min(end or total, total)
    parts = []
    for i in range(start - 1, end):
        text = (reader.pages[i].extract_text() or "").strip()
        parts.append(f"--- page {i + 1} ---\n{text or '[no text: scanned image or figure]'}")
    return "\n\n".join(parts), total


def _pptx(path: Path, start: int, end: int | None) -> tuple[str, int]:
    from pptx import Presentation

    slides = list(Presentation(str(path)).slides)
    total = len(slides)
    end = min(end or total, total)
    parts = []
    for i in range(start - 1, end):
        texts = []
        for shape in slides[i].shapes:
            if shape.has_text_frame:
                texts.append(shape.text_frame.text)
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    texts.append(" | ".join(c.text for c in row.cells))
        notes = slides[i].notes_slide.notes_text_frame.text if slides[i].has_notes_slide else ""
        body = "\n".join(t for t in texts if t.strip())
        if notes.strip():
            body += f"\n[notes] {notes}"
        parts.append(f"--- slide {i + 1} ---\n{body}")
    return "\n\n".join(parts), total


def _docx(path: Path) -> str:
    from docx import Document

    doc = Document(str(path))
    lines = [p.text for p in doc.paragraphs if p.text.strip()]
    for t in doc.tables:
        for row in t.rows:
            lines.append(" | ".join(c.text for c in row.cells))
    return "\n".join(lines)


def _xlsx(path: Path) -> str:
    from openpyxl import load_workbook

    wb = load_workbook(str(path), read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        out.append(f"--- sheet {ws.title} ---")
        for row in ws.iter_rows(values_only=True):
            if any(v is not None for v in row):
                out.append(" | ".join("" if v is None else str(v) for v in row))
    return "\n".join(out)


def extract_text(path: Path, start: int = 1, end: int | None = None, max_chars: int = 60000) -> dict:
    ext = path.suffix.lower()
    total = None
    if ext == ".pdf":
        text, total = _pdf(path, start, end)
    elif ext == ".pptx":
        text, total = _pptx(path, start, end)
    elif ext == ".docx":
        text = _docx(path)
    elif ext in (".xlsx", ".xlsm"):
        text = _xlsx(path)
    elif ext in (".txt", ".md", ".csv", ".py", ".java", ".c", ".cpp", ".h", ".sql", ".html", ".json", ".xml"):
        text = path.read_text(encoding="utf-8", errors="replace")
    elif ext == ".zip":
        with zipfile.ZipFile(path) as z:
            text = "ZIP contents:\n" + "\n".join(f"{i.filename} ({i.file_size} B)" for i in z.infolist())
    else:
        return {"path": str(path), "error": f"Cannot extract text from {ext} files; file saved at path."}
    truncated = len(text) > max_chars
    return {
        "path": str(path),
        "total_pages": total,
        "range": f"{start}-{end or total}" if total else None,
        "truncated": truncated,
        "text": text[:max_chars] + ("\n...[truncated: request a smaller page range]" if truncated else ""),
    }
