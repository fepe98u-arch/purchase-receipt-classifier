from __future__ import annotations

from io import BytesIO


def extract_pdf_text(pdf_bytes: bytes) -> str:
    try:
        import fitz  # type: ignore
    except Exception:
        return ""

    try:
        document = fitz.open(stream=BytesIO(pdf_bytes), filetype="pdf")
    except Exception:
        return ""

    texts: list[str] = []
    for page in document:
        try:
            texts.append(page.get_text("text"))
        except Exception:
            continue
    return "\n".join(part for part in texts if part).strip()
