from src.database import fetch_reviews, get_connection, init_db, list_documents, save_classification_result, save_document
from src.review_service import apply_review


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
