from __future__ import annotations

from dataclasses import asdict
import re

from .models import DocumentItem, ExtractionResult
from .validators import (
    detect_document_type,
    extract_first_amount,
    find_first_date,
    normalize_amount,
    normalize_business_number,
    validate_totals,
)


def _extract_labeled_value(text: str, label: str) -> str:
    pattern = re.compile(rf"{re.escape(label)}\s*[:=]\s*(.+)")
    for line in (text or "").splitlines():
        match = pattern.search(line)
        if match:
            return match.group(1).strip()
    return ""


def _parse_item_line(line: str) -> DocumentItem | None:
    if "|" not in line and "\t" not in line:
        return None
    parts = [part.strip() for part in re.split(r"\||\t", line) if part.strip()]
    if len(parts) < 1:
        return None

    item = DocumentItem(item_name=parts[0])
    for part in parts[1:]:
        if re.search(r"수량", part):
            item.quantity = normalize_amount(part)
        elif re.search(r"단가", part):
            item.unit_price = normalize_amount(part)
        elif re.search(r"공급가액", part):
            item.supply_amount = normalize_amount(part)
        elif re.search(r"부가세", part):
            item.vat_amount = normalize_amount(part)
        elif re.search(r"합계", part):
            item.total_amount = normalize_amount(part)
        elif not item.spec and len(part) <= 30:
            item.spec = part
    return item


def extract_fields(file_name: str, text: str) -> ExtractionResult:
    document_type = detect_document_type(file_name, text)
    supplier_name = _extract_labeled_value(text, "공급자")
    recipient_name = _extract_labeled_value(text, "공급받는자")
    supplier_number = normalize_business_number(_extract_labeled_value(text, "공급자 사업자등록번호"))
    recipient_number = normalize_business_number(_extract_labeled_value(text, "공급받는자 사업자등록번호"))
    issue_date = find_first_date(text)
    approval_number = _extract_labeled_value(text, "승인번호") or _extract_labeled_value(text, "문서번호")
    remarks = _extract_labeled_value(text, "비고")

    items: list[DocumentItem] = []
    for line in (text or "").splitlines():
        candidate = _parse_item_line(line.strip())
        if candidate:
            items.append(candidate)

    if not items:
        item_name = _extract_labeled_value(text, "품목")
        if item_name:
            items.append(DocumentItem(item_name=item_name))

    supply_amount = extract_first_amount(text, "공급가액")
    vat_amount = extract_first_amount(text, "부가세")
    total_amount = extract_first_amount(text, "합계금액")

    validation_messages: list[str] = []
    manual_input_required = False

    if supply_amount and vat_amount and total_amount:
        ok, message = validate_totals(supply_amount, vat_amount, total_amount)
        if not ok:
            validation_messages.append(message)
    elif not text.strip():
        validation_messages.append("OCR 또는 문서 텍스트를 추출할 수 없습니다.")
        manual_input_required = True

    if not supplier_name:
        validation_messages.append("공급자 정보가 인식되지 않았습니다.")
        manual_input_required = True

    if "금액확인불가" in text or "구분불가" in text:
        validation_messages.append("품목별 금액 구분이 불가합니다.")

    return ExtractionResult(
        document_type=document_type,
        file_name=file_name,
        supplier_name=supplier_name,
        supplier_business_number=supplier_number,
        recipient_name=recipient_name,
        recipient_business_number=recipient_number,
        issue_date=issue_date,
        approval_number=approval_number,
        items=items,
        remarks=remarks,
        ocr_text=text,
        validation_messages=validation_messages,
        manual_input_required=manual_input_required,
    )
