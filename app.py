from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import uuid

import streamlit as st

from src.classifier import ClassificationService
from src.database import fetch_reviews, get_connection, get_dashboard_stats, get_history, init_db, list_documents, save_classification_result, save_document
from src.export_service import export_to_xlsx
from src.ocr_provider import LocalOCRProvider, MockOCRProvider, TextPDFProvider
from src.review_service import apply_review
from src.sample_data_generator import load_sample_documents
from src.validators import is_supported_file_name

ROOT = Path(__file__).resolve().parent
RULES_PATH = ROOT / "config" / "classification_rules.json"
DB_PATH = ROOT / "purchase_classifier.db"
DISCLAIMER = (
    "본 프로그램의 분류 결과는 회계처리 추천 결과이며, "
    "회계·세무상 최종 판단을 대체하지 않습니다. 실제 거래내용과 회사의 회계정책을 확인한 후 담당자가 최종 승인해야 합니다."
)


def _read_file_bytes(uploaded_file) -> bytes:
    return uploaded_file.getvalue()


def _render_metric_columns(stats: dict[str, int]) -> None:
    col1, col2, col3 = st.columns(3)
    col1.metric("전체 업로드 증빙 수", stats.get("documents", 0))
    col2.metric("수동 검토 필요 수", stats.get("manual", 0))
    col3.metric("사용자 수정 수", stats.get("reviews", 0))


def _format_rows(documents: list[dict]) -> list[dict]:
    rows: list[dict] = []
    for doc in documents:
        rows.append(
            {
                "문서 ID": doc.get("id", ""),
                "파일명": doc.get("file_name", ""),
                "문서 유형": doc.get("document_type", ""),
                "공급자": doc.get("supplier_name", ""),
                "공급자 사업자등록번호": doc.get("supplier_business_number", ""),
                "작성일": doc.get("issue_date", ""),
                "품목": "",
                "규격": "",
                "수량": "",
                "단가": "",
                "공급가액": "",
                "부가세": "",
                "합계금액": "",
                "추천 계정과목": doc.get("recommended_category", ""),
                "추천 신뢰도": doc.get("confidence", ""),
                "추천 근거": "; ".join(doc.get("reasons", [])),
                "사용자 확정 계정과목": doc.get("user_confirmed_category", ""),
                "사용자 검토의견": doc.get("user_review_note", ""),
                "검토자": doc.get("reviewer", ""),
                "검토일": doc.get("review_date", ""),
                "처리 상태": doc.get("status", ""),
            }
        )
    return rows


def main() -> None:
    st.set_page_config(page_title="매입증빙 자동분류 지원 시스템", layout="wide")
    init_db(DB_PATH)
    connection = get_connection(DB_PATH)
    service = ClassificationService(RULES_PATH)

    st.sidebar.title("메뉴")
    page = st.sidebar.radio(
        "이동",
        [
            "대시보드",
            "증빙 업로드",
            "추출 결과 검토",
            "계정과목 분류",
            "수동 검토",
            "거래처 규칙 관리",
            "분류 이력",
            "설정",
            "프로젝트 안내",
        ],
    )

    st.title("매입증빙 자동분류 지원 시스템")
    st.caption(DISCLAIMER)

    if page == "대시보드":
        stats = get_dashboard_stats(connection)
        _render_metric_columns(stats)
        st.subheader("최근 분류 결과")
        st.dataframe(list_documents(connection), use_container_width=True)

    elif page == "증빙 업로드":
        st.subheader("파일 다중 업로드")
        uploaded_files = st.file_uploader("영수증 또는 세금계산서 업로드", type=["jpg", "jpeg", "png", "pdf"], accept_multiple_files=True)
        if uploaded_files:
            st.write("업로드 파일 목록")
            for uploaded_file in uploaded_files:
                st.write(f"- {uploaded_file.name} ({uploaded_file.size:,} bytes)")
                if not is_supported_file_name(uploaded_file.name):
                    st.warning("지원하지 않는 파일 형식입니다. 수동 입력 대상으로 표시됩니다.")
            if st.button("분석 실행"):
                provider = TextPDFProvider()
                for uploaded_file in uploaded_files:
                    file_bytes = _read_file_bytes(uploaded_file)
                    file_name = uploaded_file.name
                    if file_name.lower().endswith(".pdf"):
                        ocr_provider = provider
                    else:
                        ocr_provider = LocalOCRProvider(fallback=provider)
                    mock_text = ocr_provider.extract_text(file_name, file_bytes)
                    if not mock_text.strip():
                        mock_text = ""
                    if not mock_text.strip():
                        st.warning(f"{file_name}: OCR 실패 또는 지원 불가. 수동 입력이 필요합니다.")
                    extraction, classification = service.analyze(file_name, file_bytes, MockOCRProvider({file_name: mock_text}, default_text=mock_text), questions={}, connection=connection)
                    document_id = str(uuid.uuid4())
                    extraction.file_name = file_name
                    extraction.ocr_text = mock_text
                    save_document(connection, document_id, asdict(extraction), status="processed")
                    save_classification_result(connection, document_id, asdict(classification))
                    st.success(f"{file_name}: {classification.recommended_category} / 신뢰도 {classification.confidence}")

    elif page == "추출 결과 검토":
        st.subheader("추출된 결과")
        documents = list_documents(connection)
        st.dataframe(documents, use_container_width=True)
        if documents:
            selected = st.selectbox("검토할 문서", [doc["id"] for doc in documents])
            doc = next(doc for doc in documents if doc["id"] == selected)
            with st.form("review_form"):
                category = st.selectbox("사용자 확정 계정과목", ["원재료", "외주가공비", "소모품비", "운반비", "지급수수료", "수선비", "비품", "기타", "수동 검토 필요"])
                note = st.text_area("검토의견")
                reviewer = st.text_input("검토자")
                scope = st.selectbox("적용 범위", ["one-time", "vendor", "vendor_item"])
                if st.form_submit_button("저장"):
                    apply_review(connection, selected, category, reviewer=reviewer, note=note, scope=scope, vendor_name=doc.get("supplier_name", ""), item_name="")
                    st.success("저장했습니다.")

    elif page == "계정과목 분류":
        st.subheader("분류 결과 목록")
        st.dataframe(list_documents(connection), use_container_width=True)
        if st.button("Excel 다운로드"):
            rows = _format_rows(list_documents(connection))
            st.download_button("다운로드", export_to_xlsx(rows), file_name="purchase_classifier_results.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    elif page == "수동 검토":
        st.subheader("수동 검토 필요 항목")
        docs = [doc for doc in list_documents(connection) if doc.get("status") == "processed"]
        st.write("저장된 문서를 확인하고 필요 시 사용자 입력으로 보완합니다.")
        st.dataframe(docs, use_container_width=True)

    elif page == "거래처 규칙 관리":
        st.subheader("거래처 규칙")
        vendor = st.text_input("거래처명")
        category = st.selectbox("기본 계정과목", ["원재료", "외주가공비", "소모품비", "운반비", "지급수수료", "수선비", "비품", "기타"])
        if st.button("거래처 규칙 저장") and vendor:
            apply_review(connection, "manual", category, scope="vendor", vendor_name=vendor, item_name="")
            st.success("거래처 규칙을 저장했습니다.")

    elif page == "분류 이력":
        st.subheader("사용자 수정 이력")
        st.dataframe(fetch_reviews(connection), use_container_width=True)

    elif page == "설정":
        st.subheader("분류 기준")
        st.json(service.rules.__dict__)
        st.info("기준값은 config/classification_rules.json에서 수정할 수 있습니다.")

    elif page == "프로젝트 안내":
        st.subheader("프로젝트 소개")
        st.write(DISCLAIMER)
        st.write("증빙의 거래처·품목·문구와 사용자가 등록한 규칙을 바탕으로 계정과목을 추천하고, 추천 근거와 신뢰도를 제시하여 회계담당자의 검토 업무를 지원합니다.")
        samples = load_sample_documents()
        st.write("샘플 데이터")
        st.dataframe(samples, use_container_width=True)

    connection.close()


if __name__ == "__main__":
    main()
