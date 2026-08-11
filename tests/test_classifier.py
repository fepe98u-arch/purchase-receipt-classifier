import json
from pathlib import Path

from src.classifier import ClassificationService
from src.models import ExtractionResult, DocumentItem
from src.ocr_provider import MockOCRProvider
from src.rule_engine import RuleSet, classify, load_rules

ROOT = Path(__file__).resolve().parents[1]
RULES_PATH = ROOT / "config" / "classification_rules.json"
SAMPLES_PATH = ROOT / "data" / "sample" / "sample_documents.json"


def _service() -> ClassificationService:
    return ClassificationService(RULES_PATH)


def _classify_text(file_name: str, text: str):
    extraction, classification = _service().analyze(file_name, text.encode("utf-8"), MockOCRProvider({file_name: text}), questions={})
    return extraction, classification


def test_sample_documents_expected_results() -> None:
    samples = json.loads(SAMPLES_PATH.read_text(encoding="utf-8"))
    expected = {
        "sample-1": "원재료",
        "sample-2": "외주가공비",
        "sample-3": "수동 검토 필요",
        "sample-4": "소모품비",
        "sample-5": "운반비",
        "sample-6": "수동 검토 필요",
    }
    for sample in samples:
        _, classification = _service().analyze(
            f"{sample['id']}.pdf",
            sample["text"].encode("utf-8"),
            MockOCRProvider({f"{sample['id']}.pdf": sample["text"]}),
            questions=sample.get("questions", {}),
        )
        assert classification.recommended_category == expected[sample["id"]]


def test_vendor_rule_priority_over_keywords() -> None:
    rules = load_rules(RULES_PATH)
    rules.vendor_rules.append({"vendor": "가상메탈", "category": "원재료"})
    extraction = ExtractionResult(
        file_name="test.pdf",
        supplier_name="가상메탈 주식회사",
        ocr_text="공급자: 가상메탈 주식회사\n품목: 절삭가공비",
        items=[DocumentItem(item_name="절삭가공비")],
    )
    result = classify(extraction, rules)
    assert result.recommended_category == "원재료"


def test_vendor_item_rule_priority_over_keywords() -> None:
    rules = load_rules(RULES_PATH)
    rules.vendor_item_rules.append({"vendor": "정밀가공테크", "item": "알루미늄", "category": "외주가공비"})
    extraction = ExtractionResult(
        file_name="test.pdf",
        supplier_name="정밀가공테크 주식회사",
        ocr_text="공급자: 정밀가공테크 주식회사\n품목: 알루미늄 판재",
        items=[DocumentItem(item_name="알루미늄 판재")],
    )
    result = classify(extraction, rules)
    assert result.recommended_category == "외주가공비"


def test_history_boosts_previous_category() -> None:
    rules = load_rules(RULES_PATH)
    extraction = ExtractionResult(
        file_name="test.pdf",
        supplier_name="가상메탈 주식회사",
        ocr_text="공급자: 가상메탈 주식회사\n품목: 부품",
        items=[DocumentItem(item_name="부품")],
    )
    result = classify(extraction, rules, history=[{"supplier_name": "가상메탈 주식회사", "confirmed_category": "원재료"}])
    assert result.recommended_category == "원재료"


def test_conflict_goes_to_manual_review() -> None:
    rules = load_rules(RULES_PATH)
    extraction = ExtractionResult(
        file_name="test.pdf",
        supplier_name="복합제조파트너",
        ocr_text="공급자: 복합제조파트너\n품목: 알루미늄 절곡 가공",
        items=[DocumentItem(item_name="알루미늄 절곡 가공")],
    )
    result = classify(extraction, rules)
    assert result.recommended_category == "수동 검토 필요"
    assert result.manual_review_required


def test_low_ocr_quality_goes_to_manual_review() -> None:
    rules = load_rules(RULES_PATH)
    extraction = ExtractionResult(file_name="test.pdf", manual_input_required=True)
    result = classify(extraction, rules)
    assert result.recommended_category == "수동 검토 필요"


def test_multi_item_ambiguous_doc_goes_to_manual_review() -> None:
    rules = load_rules(RULES_PATH)
    extraction = ExtractionResult(
        file_name="test.pdf",
        supplier_name="복합제조파트너",
        ocr_text="공급자: 복합제조파트너\n품목: 스테인리스 판재 | 공급가액 구분불가\n품목: 절곡 가공비 | 공급가액 구분불가",
        items=[DocumentItem(item_name="스테인리스 판재"), DocumentItem(item_name="절곡 가공비")],
    )
    result = classify(extraction, rules)
    assert result.recommended_category == "수동 검토 필요"
