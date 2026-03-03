from __future__ import annotations
from typing import Tuple
import io

def _read_txt(file_bytes: bytes) -> str:
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return file_bytes.decode(enc, errors="ignore")
        except Exception:
            continue
    return file_bytes.decode("utf-8", errors="ignore")

def load_text(file_name: str, file_bytes: bytes) -> Tuple[str, str]:
    """Return (text, method). Heuristic first. OCR handled elsewhere."""
    name = (file_name or "").lower()
    if name.endswith(".txt"):
        return _read_txt(file_bytes), "txt"

    if name.endswith(".docx"):
        try:
            from docx import Document
            doc = Document(io.BytesIO(file_bytes))
            parts = []
            for p in doc.paragraphs:
                if p.text and p.text.strip():
                    parts.append(p.text.strip())
            return "\n".join(parts), "docx"
        except Exception:
            return _read_txt(file_bytes), "docx_fallback"

    if name.endswith(".pdf"):
        # 1) pdfplumber
        try:
            import pdfplumber
            text_parts = []
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                for page in pdf.pages:
                    t = page.extract_text() or ""
                    if t.strip():
                        text_parts.append(t)
            text = "\n".join(text_parts).strip()
            if text:
                return text, "pdfplumber"
        except Exception:
            pass

        # 2) pymupdf text
        try:
            import fitz  # pymupdf
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            parts = []
            for page in doc:
                t = page.get_text("text") or ""
                if t.strip():
                    parts.append(t)
            text = "\n".join(parts).strip()
            if text:
                return text, "pymupdf_text"
        except Exception:
            pass

        # 3) fallback to bytes decode
        return _read_txt(file_bytes), "pdf_fallback"

    return _read_txt(file_bytes), "unknown"
