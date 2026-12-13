"""실제 서류 모양 샘플(tools/generate_realistic_samples.py로 만든 것)이 정답대로 분류되는지 확인."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.classifier import ClassificationService
from src.ocr_provider import MockOCRProvider, TextPDFProvider

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DIR = ROOT / "data" / "sample" / "realistic"

EXPECTED = {
    "01_전자세금계산서_대성금속.pdf": ("원재료", "(주)대성금속"),
    "02_전자세금계산서_정밀가공테크.pdf": ("외주가공비", "정밀가공테크(주)"),
    "03_카드영수증_오피스문구.pdf": ("소모품비", "오피스문구 안산점"),
    "04_전자세금계산서_한빛로지스.pdf": ("운반비", "한빛로지스(주)"),
    "05_거래명세표_동아스틸.pdf": ("원재료", "동아스틸"),
    "06_카드영수증_가상공구상사.pdf": ("수선비", "가상공구상사"),
    "07_전자세금계산서_복합제조파트너.pdf": ("수동 검토 필요", "복합제조파트너(주)"),
    "08_카드영수증_가상가구몰.pdf": ("비품", "가상가구몰"),
}


@pytest.mark.parametrize("file_name", sorted(EXPECTED))
def test_realistic_sample_is_classified_correctly(file_name: str) -> None:
    path = SAMPLE_DIR / file_name
    if not path.is_file():
        pytest.skip("샘플이 없음: python tools/generate_realistic_samples.py 로 만들 수 있음")
    data = path.read_bytes()
    text = TextPDFProvider().extract_text(file_name, data)
    extraction, result = ClassificationService(ROOT / "config" / "classification_rules.json").analyze(
        file_name, data, MockOCRProvider({file_name: text}, default_text=text), questions={}
    )
    category, supplier = EXPECTED[file_name]
    assert extraction.supplier_name == supplier
    assert extraction.items, "품목을 하나도 못 읽음"
    assert result.recommended_category == category
