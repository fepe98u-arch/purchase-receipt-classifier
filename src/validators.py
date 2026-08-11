from __future__ import annotations

from datetime import datetime
import re
from pathlib import Path

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}
DATE_PATTERNS = [
    re.compile(r"(?P<year>\d{4})[./-](?P<month>\d{1,2})[./-](?P<day>\d{1,2})"),
    re.compile(r"(?P<year>\d{4})년\s*(?P<month>\d{1,2})월\s*(?P<day>\d{1,2})일"),
]

BUSINESS_NUMBER_PATTERN = re.compile(r"\b(\d{3})-?(\d{2})-?(\d{5})\b")
AMOUNT_PATTERN = re.compile(r"[-+]?\d[\d,]*")


def is_supported_file_name(file_name: str) -> bool:
    return Path(file_name.lower()).suffix in SUPPORTED_EXTENSIONS


def normalize_business_number(value: str) -> str:
    match = BUSINESS_NUMBER_PATTERN.search(value or "")
    if not match:
        return ""
    return f"{match.group(1)}-{match.group(2)}-{match.group(3)}"


def is_valid_business_number(value: str) -> bool:
    normalized = normalize_business_number(value)
    if not normalized:
        return False
    digits = normalized.replace("-", "")
    weights = [1, 3, 7, 1, 3, 7, 1, 3, 5]
    total = sum(int(digits[i]) * weights[i] for i in range(9))
    total += (int(digits[8]) * 5) // 10
    return (10 - (total % 10)) % 10 == int(digits[-1])


def normalize_amount(value: str | int | float | None) -> str:
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return f"{int(value):,}"
    text = str(value).strip()
    if not text:
        return ""
    digits = re.sub(r"[^0-9-]", "", text)
    if digits in {"", "-"}:
        return ""
    return f"{int(digits):,}"


def amount_to_int(value: str | int | float | None) -> int | None:
    normalized = normalize_amount(value)
    if not normalized:
        return None
    return int(normalized.replace(",", ""))


def normalize_date(value: str) -> str:
    text = (value or "").strip()
    for pattern in DATE_PATTERNS:
        match = pattern.search(text)
        if match:
            year = int(match.group("year"))
            month = int(match.group("month"))
            day = int(match.group("day"))
            try:
                return datetime(year, month, day).strftime("%Y-%m-%d")
            except ValueError:
                return ""
    return ""


def find_first_date(text: str) -> str:
    for line in (text or "").splitlines():
        normalized = normalize_date(line)
        if normalized:
            return normalized
    return ""


def extract_first_amount(text: str, label: str) -> str:
    pattern = re.compile(rf"{re.escape(label)}\s*[:=]?\s*([\d,]+)")
    match = pattern.search(text or "")
    if match:
        return normalize_amount(match.group(1))
    return ""


def validate_totals(supply_amount: str, vat_amount: str, total_amount: str) -> tuple[bool, str]:
    supply = amount_to_int(supply_amount)
    vat = amount_to_int(vat_amount)
    total = amount_to_int(total_amount)
    if supply is None or vat is None or total is None:
        return False, "공급가액, 부가세, 합계금액 중 일부가 비어 있습니다."
    if supply + vat != total:
        return False, "공급가액 + 부가세와 합계금액이 일치하지 않습니다."
    return True, ""


def detect_document_type(file_name: str, text: str) -> str:
    lower_name = file_name.lower()
    text = text or ""
    if "세금계산서" in lower_name or "세금계산서" in text:
        return "세금계산서"
    if "거래명세" in lower_name or "거래명세" in text:
        return "거래명세표"
    if "카드" in lower_name or "카드" in text:
        return "카드영수증"
    if "영수증" in lower_name or "영수증" in text:
        return "영수증"
    return "미분류"
