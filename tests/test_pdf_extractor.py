import sys
import types

from src.pdf_extractor import extract_pdf_text


class _FakePage:
    def __init__(self, text: str) -> None:
        self._text = text

    def get_text(self, kind: str) -> str:
        assert kind == "text"
        return self._text


class _FakeDocument:
    def __init__(self) -> None:
        self.pages = [_FakePage("첫째 줄"), _FakePage("둘째 줄")]

    def __iter__(self):
        return iter(self.pages)


def test_pdf_text_extraction_from_fake_fitz(monkeypatch) -> None:
    fake_module = types.SimpleNamespace(open=lambda stream, filetype: _FakeDocument())
    monkeypatch.setitem(sys.modules, "fitz", fake_module)
    assert extract_pdf_text(b"fake-pdf") == "첫째 줄\n둘째 줄"
