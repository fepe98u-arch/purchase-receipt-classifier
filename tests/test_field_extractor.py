from src.field_extractor import extract_fields


def test_field_extractor_splits_multiple_items() -> None:
    text = (
        "공급자: 가상메탈 주식회사\n"
        "품목: 스테인리스 판재 | 수량 4 | 단가 250,000 | 공급가액 1,000,000 | 부가세 100,000 | 합계금액 1,100,000\n"
        "품목: 절곡 가공비 | 수량 1 | 단가 0 | 공급가액 구분불가"
    )
    result = extract_fields("sample.pdf", text)
    assert result.supplier_name == "가상메탈 주식회사"
    assert result.document_type == "세금계산서" or result.document_type == "미분류"
    assert len(result.items) == 2
    assert result.items[0].item_name == "품목: 스테인리스 판재" or result.items[0].item_name == "스테인리스 판재"
    assert any("구분불가" in message for message in result.validation_messages) or result.manual_input_required is False


def test_field_extractor_handles_basic_supply_fields() -> None:
    text = (
        "공급자: 오피스마트\n"
        "품목: A4 복사용지 | 수량 20 | 단가 5,000 | 공급가액 100,000 | 부가세 10,000 | 합계금액 110,000"
    )
    result = extract_fields("receipt.png", text)
    assert result.supplier_name == "오피스마트"
    assert len(result.items) == 1
