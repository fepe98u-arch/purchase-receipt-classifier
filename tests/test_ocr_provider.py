from src.ocr_provider import MockOCRProvider


def test_mock_ocr_provider_returns_configured_text() -> None:
    provider = MockOCRProvider({"sample.pdf": "공급자: 가상메탈 주식회사"})
    assert provider.extract_text("sample.pdf", b"") == "공급자: 가상메탈 주식회사"
    assert provider.extract_text("other.pdf", b"") == ""
