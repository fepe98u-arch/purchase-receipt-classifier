from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class DocumentItem:
    item_name: str = ""
    spec: str = ""
    quantity: str = ""
    unit_price: str = ""
    supply_amount: str = ""
    vat_amount: str = ""
    total_amount: str = ""
    note: str = ""


@dataclass
class ExtractionResult:
    document_type: str = ""
    file_name: str = ""
    supplier_name: str = ""
    supplier_business_number: str = ""
    recipient_name: str = ""
    recipient_business_number: str = ""
    issue_date: str = ""
    approval_number: str = ""
    items: list[DocumentItem] = field(default_factory=list)
    remarks: str = ""
    ocr_text: str = ""
    validation_messages: list[str] = field(default_factory=list)
    manual_input_required: bool = False


@dataclass
class ClassificationResult:
    recommended_category: str = "수동 검토 필요"
    raw_material_score: int = 0
    outsourcing_score: int = 0
    other_score: int = 0
    confidence: int = 0
    reasons: list[str] = field(default_factory=list)
    applied_rules: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    manual_review_required: bool = True
    user_confirmed_category: str = ""
    user_review_note: str = ""


@dataclass
class ReviewRecord:
    document_id: str
    category: str
    reviewer: str = ""
    note: str = ""
    scope: str = "one-time"
    vendor_name: str = ""
    item_name: str = ""
    created_at: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
