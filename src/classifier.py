from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import sqlite3
from typing import Any

from .database import get_active_vendor_item_rules, get_active_vendor_rules, get_history
from .field_extractor import extract_fields
from .ocr_provider import OCRProvider
from .rule_engine import RuleSet, classify, load_rules


class ClassificationService:
    def __init__(self, rules_path: str | Path) -> None:
        self.rules = load_rules(rules_path)

    def analyze(
        self,
        file_name: str,
        file_bytes: bytes,
        ocr_provider: OCRProvider,
        history: list[dict[str, Any]] | None = None,
        questions: dict[str, str] | None = None,
        connection: sqlite3.Connection | None = None,
    ):
        text = ocr_provider.extract_text(file_name, file_bytes)
        extraction = extract_fields(file_name, text)

        rules = self.rules
        if connection is not None:
            history = (history or []) + get_history(connection, extraction.supplier_name)
            db_vendor_rules = get_active_vendor_rules(connection)
            db_vendor_item_rules = get_active_vendor_item_rules(connection)
            if db_vendor_rules or db_vendor_item_rules:
                rules = replace(
                    rules,
                    vendor_rules=[*rules.vendor_rules, *db_vendor_rules],
                    vendor_item_rules=[*rules.vendor_item_rules, *db_vendor_item_rules],
                )

        classification = classify(extraction, rules, history=history, questions=questions)
        return extraction, classification
