from __future__ import annotations

from pathlib import Path
from typing import Any

from .field_extractor import extract_fields
from .ocr_provider import OCRProvider
from .rule_engine import RuleSet, classify, load_rules


class ClassificationService:
    def __init__(self, rules_path: str | Path) -> None:
        self.rules = load_rules(rules_path)

    def analyze(self, file_name: str, file_bytes: bytes, ocr_provider: OCRProvider, history: list[dict[str, Any]] | None = None, questions: dict[str, str] | None = None):
        text = ocr_provider.extract_text(file_name, file_bytes)
        extraction = extract_fields(file_name, text)
        classification = classify(extraction, self.rules, history=history, questions=questions)
        return extraction, classification
