from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .pdf_extractor import extract_pdf_text


class OCRProvider(ABC):
    @abstractmethod
    def extract_text(self, file_name: str, file_bytes: bytes) -> str:
        raise NotImplementedError


class TextPDFProvider(OCRProvider):
    def extract_text(self, file_name: str, file_bytes: bytes) -> str:
        if Path(file_name.lower()).suffix == ".pdf":
            return extract_pdf_text(file_bytes)
        return ""


@dataclass
class MockOCRProvider(OCRProvider):
    responses: dict[str, str]
    default_text: str = ""

    def extract_text(self, file_name: str, file_bytes: bytes) -> str:
        return self.responses.get(file_name, self.default_text)


class LocalOCRProvider(OCRProvider):
    def __init__(self, fallback: OCRProvider | None = None) -> None:
        self.fallback = fallback or TextPDFProvider()

    def extract_text(self, file_name: str, file_bytes: bytes) -> str:
        if Path(file_name.lower()).suffix == ".pdf":
            text = extract_pdf_text(file_bytes)
            if text.strip():
                return text

        try:
            from paddleocr import PaddleOCR  # type: ignore
        except Exception:
            return ""

        try:
            import tempfile
            from PIL import Image  # type: ignore
        except Exception:
            return ""

        try:
            with tempfile.NamedTemporaryFile(suffix=Path(file_name).suffix or ".png", delete=True) as temp_file:
                temp_file.write(file_bytes)
                temp_file.flush()
                ocr = PaddleOCR(use_angle_cls=True, lang="korean")
                result = ocr.ocr(temp_file.name, cls=True)
        except Exception:
            return ""

        lines: list[str] = []
        for page in result or []:
            for row in page or []:
                try:
                    lines.append(row[1][0])
                except Exception:
                    continue
        return "\n".join(lines).strip()
