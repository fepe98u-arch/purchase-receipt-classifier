from pathlib import Path

from src.classifier import ClassificationService
from src.database import fetch_reviews, get_connection, init_db, list_documents, save_classification_result, save_document
from src.ocr_provider import MockOCRProvider
from src.review_service import apply_review

RULES_PATH = Path(__file__).resolve().parents[1] / "config" / "classification_rules.json"


def test_user_review_and_rule_storage(tmp_path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    connection = get_connection(db_path)

    extraction = {
        "file_name": "sample.pdf",
        "document_type": "세금계산서",
        "supplier_name": "가상메탈 주식회사",
        "supplier_business_number": "",
        "recipient_name": "",
        "recipient_business_number": "",
        "issue_date": "2026-07-23",
        "approval_number": "",
        "ocr_text": "공급자: 가상메탈 주식회사\n품목: 알루미늄 판재",
        "items": [],
    }
    save_document(connection, "doc-1", extraction)
    save_classification_result(connection, "doc-1", {"recommended_category": "원재료", "confidence": 90})
    apply_review(connection, "doc-1", "원재료", reviewer="홍길동", note="확인 완료", scope="vendor", vendor_name="가상메탈 주식회사")

    documents = list_documents(connection)
    assert len(documents) == 1
    reviews = fetch_reviews(connection)
    assert reviews[0]["category"] == "원재료"
    vendor_row = connection.execute("SELECT default_category FROM vendors WHERE vendor_name = ?", ("가상메탈 주식회사",)).fetchone()
    assert vendor_row[0] == "원재료"
    connection.close()


def test_saved_vendor_rule_feeds_back_into_future_classification(tmp_path) -> None:
    """A vendor rule saved via apply_review must actually change future classifications,
    not just sit unused in the database."""
    db_path = tmp_path / "test.db"
    init_db(db_path)
    connection = get_connection(db_path)
    service = ClassificationService(RULES_PATH)

    file_name = "doc.pdf"
    text = "공급자: 복합제조파트너\n품목: 알루미늄 절곡 가공"

    _, before = service.analyze(
        file_name, text.encode("utf-8"), MockOCRProvider({file_name: text}), questions={}, connection=connection
    )
    assert before.recommended_category == "수동 검토 필요"

    apply_review(connection, "doc-1", "외주가공비", scope="vendor", vendor_name="복합제조파트너")

    _, after = service.analyze(
        file_name, text.encode("utf-8"), MockOCRProvider({file_name: text}), questions={}, connection=connection
    )
    assert after.recommended_category == "외주가공비"
    assert not after.manual_review_required

    connection.close()
