"""Extract plain text from .txt, .pdf, and .docx for the medical scribe pipeline."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Tuple


def extract_text_from_bytes(content: bytes, filename: str) -> Tuple[str, str]:
    """
    Returns (extracted_text, format_label).
    Raises ValueError for unsupported type or empty extraction.
    """
    suffix = Path(filename or "").suffix.lower()
    if suffix == ".txt":
        text = content.decode("utf-8", errors="replace").strip()
        if not text:
            raise ValueError("Text file is empty.")
        return text, "txt"

    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise ValueError("PDF support requires the 'pypdf' package.") from exc
        reader = PdfReader(io.BytesIO(content))
        parts: list[str] = []
        for page in reader.pages:
            t = page.extract_text() or ""
            if t.strip():
                parts.append(t.strip())
        text = "\n\n".join(parts).strip()
        if not text:
            raise ValueError(
                "No text could be read from this PDF. It may be scanned images only — try OCR or a text-based export."
            )
        return text, "pdf"

    if suffix == ".docx":
        try:
            from docx import Document
        except ImportError as exc:
            raise ValueError("Word support requires the 'python-docx' package.") from exc
        document = Document(io.BytesIO(content))
        lines = [p.text.strip() for p in document.paragraphs if p.text and p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    lines.append(" | ".join(cells))
        text = "\n".join(lines).strip()
        if not text:
            raise ValueError("No text found in this Word document.")
        return text, "docx"

    raise ValueError(f"Unsupported file type: {suffix or '(none)'}. Use .txt, .pdf, or .docx.")
