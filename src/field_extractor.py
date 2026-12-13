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


# ---- 실제 양식(표로 된 세금계산서, 거래명세표, 카드전표) 읽기 ----
# PDF에서 글자를 뽑으면 표의 칸이 한 줄씩 나온다. 예) "상호" ⏎ "(법인명)" ⏎ "정밀가공테크(주)"

FORM_LABELS = {
    "등록번호", "사업자번호", "상호", "(법인명)", "상호(법인명)", "성명", "대표자", "사업장", "주소", "업태", "종목", "이메일",
    "작성일자", "공급가액", "세액", "수정사유", "비고", "월", "일", "No", "품목", "품명", "상품명", "규격", "수량", "단가",
    "금액", "합계금액", "현금", "수표", "어음", "외상미수금", "공", "급", "자", "받", "는",
}
ITEM_HEADERS = {"품목", "품명", "상품명"}
ITEM_END = re.compile(r"^(합\s*계|과세물품가액|공급가액\s*합계|부\s*가\s*세|비고\s*[:：])")
HANGUL = re.compile(r"[가-힣]")


def _lines(text: str) -> list[str]:
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def _values_after_label(lines: list[str], labels: set[str]) -> list[str]:
    """표에서 '상호' 같은 칸 이름 바로 다음에 나오는 값을 순서대로 모은다."""
    values = []
    for i, line in enumerate(lines):
        if line.replace(" ", "") not in labels:
            continue
        for nxt in lines[i + 1 : i + 3]:
            if nxt.replace(" ", "") in FORM_LABELS:
                continue
            values.append(nxt)
            break
    return values


def _form_items(lines: list[str]) -> list[DocumentItem]:
    """품목 칸 아래의 줄들에서 품목 이름만 골라낸다 (숫자·규격 칸은 건너뜀)."""
    items: list[DocumentItem] = []
    inside = False
    for line in lines:
        compact = line.replace(" ", "")
        if compact in ITEM_HEADERS:
            inside = True
            continue
        if not inside:
            continue
        if ITEM_END.match(line):
            inside = False
            continue
        if compact in FORM_LABELS or not HANGUL.search(line):
            continue
        items.append(DocumentItem(item_name=line))
    return items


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
    lines = _lines(text)
    company_names = _values_after_label(lines, {"상호", "상호(법인명)"})
    reg_numbers = [normalize_business_number(v) for v in _values_after_label(lines, {"등록번호", "사업자번호"})]

    supplier_name = (
        _extract_labeled_value(text, "공급자")
        or _extract_labeled_value(text, "가맹점명")
        or _extract_labeled_value(text, "상호")
        or (company_names[0] if company_names else "")
    )
    recipient_name = _extract_labeled_value(text, "공급받는자") or (company_names[1] if len(company_names) > 1 else "")
    supplier_number = normalize_business_number(
        _extract_labeled_value(text, "공급자 사업자등록번호") or _extract_labeled_value(text, "사업자번호")
    ) or (reg_numbers[0] if reg_numbers else "")
    recipient_number = normalize_business_number(_extract_labeled_value(text, "공급받는자 사업자등록번호")) or (
        reg_numbers[1] if len(reg_numbers) > 1 else ""
    )
    issue_date = find_first_date(text)
    approval_number = _extract_labeled_value(text, "승인번호") or _extract_labeled_value(text, "문서번호")
    remarks = _extract_labeled_value(text, "비고")
    if not remarks:
        remark_values = [v for v in _values_after_label(lines, {"비고"}) if HANGUL.search(v) and not ITEM_END.match(v)]
        remarks = remark_values[0] if remark_values else ""

    items: list[DocumentItem] = []
    for line in (text or "").splitlines():
        candidate = _parse_item_line(line.strip())
        if candidate:
            items.append(candidate)

    if not items:
        item_name = _extract_labeled_value(text, "품목")
        if item_name:
            items.append(DocumentItem(item_name=item_name))
    if not items:
        items = _form_items(lines)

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
