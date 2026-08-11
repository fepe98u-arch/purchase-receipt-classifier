from src.validators import (
    amount_to_int,
    is_supported_file_name,
    is_valid_business_number,
    normalize_amount,
    normalize_business_number,
    normalize_date,
    validate_totals,
)


def _make_valid_business_number(prefix_nine: str) -> str:
    digits = [int(ch) for ch in prefix_nine]
    weights = [1, 3, 7, 1, 3, 7, 1, 3, 5]
    total = sum(d * w for d, w in zip(digits, weights))
    total += (digits[8] * 5) // 10
    check_digit = (10 - (total % 10)) % 10
    return f"{prefix_nine[:3]}-{prefix_nine[3:5]}-{prefix_nine[5:]}{check_digit}"


def test_supported_file_name_validation() -> None:
    assert is_supported_file_name("invoice.jpg")
    assert is_supported_file_name("invoice.PDF")
    assert not is_supported_file_name("invoice.hwp")


def test_date_and_amount_normalization() -> None:
    assert normalize_date("2026-07-23") == "2026-07-23"
    assert normalize_date("2026년 7월 3일") == "2026-07-03"
    assert normalize_amount("1,200,000원") == "1,200,000"
    assert amount_to_int("1,200,000원") == 1200000


def test_business_number_validation() -> None:
    business_number = _make_valid_business_number("123456789")
    assert normalize_business_number(business_number) == f"{business_number[:3]}-{business_number[4:6]}-{business_number[7:]}"
    assert is_valid_business_number(business_number)


def test_total_validation() -> None:
    ok, message = validate_totals("1,000,000", "100,000", "1,100,000")
    assert ok
    assert message == ""

    ok, message = validate_totals("1,000,000", "100,000", "1,000,000")
    assert not ok
    assert message
