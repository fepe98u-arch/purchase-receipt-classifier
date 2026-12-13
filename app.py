from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import uuid

import pandas as pd
import pymupdf
import streamlit as st

from src.classifier import ClassificationService
from src.database import (
    fetch_reviews,
    get_connection,
    init_db,
    list_documents_with_classification,
    list_upload_batches,
    save_classification_result,
    save_document,
)
from src.export_service import export_to_xlsx
from src.ocr_provider import LocalOCRProvider, MockOCRProvider, TextPDFProvider
from src.review_service import apply_review
from src.validators import is_supported_file_name

ROOT = Path(__file__).resolve().parent
RULES_PATH = ROOT / "config" / "classification_rules.json"
DB_PATH = ROOT / "purchase_classifier.db"
SAMPLE_DIR = ROOT / "data" / "sample" / "documents"
UPLOAD_DIR = ROOT / "uploads"  # 올린 원본 파일 보관 (깃에는 안 올라감)

APP_NAME = "영수증 분류 도우미"
NOTICE = "프로그램이 고른 분류는 '추천'이에요. 최종 결정은 담당자가 확인한 뒤에 해주세요."

# 저장할 때 쓰는 이름 → 화면에 보여줄 쉬운 이름
NEEDS_CHECK = "수동 검토 필요"
CATEGORY_HELP = {
    "원재료": "제품을 만드는 데 들어가는 재료 (철판, 원단, 부품 등)",
    "외주가공비": "다른 회사에 가공·조립을 맡기고 낸 돈",
    "소모품비": "금방 쓰고 없어지는 물건 (사무용품, 장갑 등)",
    "운반비": "택배, 화물 운송에 낸 돈",
    "지급수수료": "서비스 이용료, 수수료",
    "수선비": "고장 난 것을 고친 비용",
    "비품": "오래 쓰는 물건 (책상, 의자, 공구 등)",
    "기타": "위 어디에도 해당하지 않는 것",
}
CATEGORIES = list(CATEGORY_HELP)
SCOPE_LABELS = {
    "one-time": "이 서류만 바꾸기",
    "vendor": "이 거래처는 앞으로도 계속 이 분류로",
}


def show_category(name: str) -> str:
    return "확인 필요" if name in ("", NEEDS_CHECK, None) else name


def show_certainty(score, category: str = "") -> str:
    if category in ("", NEEDS_CHECK):
        return "헷갈려요"
    try:
        score = int(score)
    except (TypeError, ValueError):
        return "-"
    if score >= 85:
        return "확실해요"
    if score >= 60:
        return "아마 맞아요"
    return "잘 모르겠어요"


@st.cache_resource
def get_service() -> ClassificationService:
    return ClassificationService(RULES_PATH)


def open_db():
    init_db(DB_PATH)
    return get_connection(DB_PATH)


ALL_BATCHES = "전체"
BATCH_PAGES = ("home", "results", "check")


def show_time(batch: str) -> str:
    """'2026-12-13 10:50:12' → '12월 13일 오전 10:50'"""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            t = datetime.strptime(batch, fmt)
            break
        except ValueError:
            continue
    else:
        return batch
    half = "오전" if t.hour < 12 else "오후"
    hour = t.hour % 12 or 12
    return f"{t.month}월 {t.day}일 {half} {hour}:{t.minute:02d}"


def pick_batch(connection, page: str) -> str | None:
    """올린 묶음 고르는 칸. 처음엔 가장 최근(또는 방금 올린) 묶음이 선택됨."""
    batches = list_upload_batches(connection)
    if not batches:
        return None
    counts = {b["batch"]: b["count"] for b in batches}
    options = list(counts) + [ALL_BATCHES]
    last = st.session_state.get("last_batch")
    index = options.index(last) if last in options else 0
    choice = st.selectbox(
        "언제 올린 서류를 볼까요?",
        options,
        index=index,
        format_func=lambda b: "전체 보기" if b == ALL_BATCHES else f"{show_time(b)}에 올린 서류 · {counts[b]}건",
        key=f"batch_{page}",
    )
    st.session_state["last_batch"] = choice
    return choice


def load_documents(connection, batch: str | None = None) -> list[dict]:
    """서류 목록 + 사람이 마지막으로 고친 분류를 합쳐서 돌려줌."""
    if batch == ALL_BATCHES:
        batch = None
    documents = list_documents_with_classification(connection, batch)
    latest_fix: dict[str, dict] = {}
    for review in fetch_reviews(connection):  # 최신순
        latest_fix.setdefault(review["document_id"], review)
    for doc in documents:
        fix = latest_fix.get(doc["id"])
        doc["fixed_category"] = fix["category"] if fix else ""
        doc["final_category"] = doc["fixed_category"] or doc.get("recommended_category", "")
        doc["needs_check"] = doc["final_category"] in ("", NEEDS_CHECK)
    return documents


def easy_reasons(reasons: list[str]) -> str:
    text = " / ".join(reasons)
    return text.replace("원재료 키워드", "재료로 보이는 단어").replace("외주가공비 키워드", "가공을 맡긴 것으로 보이는 단어")


def documents_table(documents: list[dict]) -> pd.DataFrame:
    rows = []
    for doc in documents:
        if doc["fixed_category"]:
            state = "담당자가 확인함"
        elif doc["needs_check"]:
            state = "확인 필요"
        else:
            state = "자동 분류됨"
        rows.append(
            {
                "상태": state,
                "올린 시각": show_time(doc.get("upload_batch", "")),
                "파일 이름": doc.get("file_name", ""),
                "거래처": doc.get("supplier_name", "") or "-",
                "서류 날짜": doc.get("issue_date", "") or "-",
                "분류": show_category(doc["final_category"]),
                "프로그램 판단": show_certainty(doc.get("confidence"), doc.get("recommended_category", "")),
                "이렇게 판단한 이유": easy_reasons(doc.get("reasons", [])),
            }
        )
    return pd.DataFrame(rows)


def excel_rows(documents: list[dict]) -> list[dict]:
    return [
        {
            "올린 시각": doc.get("upload_batch", ""),
            "파일 이름": doc.get("file_name", ""),
            "서류 종류": doc.get("document_type", ""),
            "거래처": doc.get("supplier_name", ""),
            "거래처 사업자번호": doc.get("supplier_business_number", ""),
            "서류 날짜": doc.get("issue_date", ""),
            "프로그램 추천 분류": show_category(doc.get("recommended_category", "")),
            "프로그램 판단": show_certainty(doc.get("confidence"), doc.get("recommended_category", "")),
            "판단 이유": easy_reasons(doc.get("reasons", [])),
            "담당자가 정한 분류": doc.get("fixed_category", ""),
            "최종 분류": show_category(doc["final_category"]),
        }
        for doc in documents
    ]


def save_original(document_id: str, file_name: str, data: bytes) -> None:
    UPLOAD_DIR.mkdir(exist_ok=True)
    (UPLOAD_DIR / f"{document_id}{Path(file_name).suffix.lower()}").write_bytes(data)


def find_original(doc: dict) -> Path | None:
    """올릴 때 보관한 원본 파일. 예전에 올린 샘플은 샘플 폴더에서 찾음."""
    for path in UPLOAD_DIR.glob(f"{doc['id']}.*"):
        return path
    sample = SAMPLE_DIR / doc.get("file_name", "")
    return sample if doc.get("file_name") and sample.is_file() else None


@st.cache_data(max_entries=50)
def pdf_pages_as_images(path: str, modified: float) -> list[bytes]:
    with pymupdf.open(path) as pdf:
        return [page.get_pixmap(dpi=110).tobytes("png") for page in list(pdf)[:10]]


def show_original(doc: dict) -> None:
    path = find_original(doc)
    if path is None:
        st.write("원본 파일이 보관돼 있지 않아요. 이 기능을 만들기 전에 올린 서류라서 그래요. 다시 올리면 볼 수 있어요.")
        return
    with st.container(height=720, border=True):
        if path.suffix == ".pdf":
            for image in pdf_pages_as_images(str(path), path.stat().st_mtime):
                st.image(image)
        else:
            st.image(str(path))
    st.download_button(
        "원본 파일 내려받기",
        path.read_bytes(),
        file_name=doc.get("file_name") or path.name,
        icon=":material/download:",
        key=f"orig_{doc['id']}",
    )


def fix_form(connection, documents: list[dict], key: str) -> None:
    """서류 하나를 골라 원본을 보면서 분류를 고치는 칸."""
    labels = {f"{doc.get('file_name', '')}  ·  {doc.get('supplier_name', '') or '거래처 모름'}": doc for doc in documents}
    picked = st.selectbox("서류 고르기", list(labels), key=f"{key}_doc")
    doc = labels[picked]
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown("**원본 서류**")
        show_original(doc)
    with right, st.form(key, border=True):
        st.markdown(f"**프로그램 추천:** {show_category(doc.get('recommended_category', ''))}")
        if doc.get("reasons"):
            st.caption(easy_reasons(doc["reasons"]))
        category = st.selectbox("올바른 분류", CATEGORIES)
        scope = st.radio("어디까지 바꿀까요?", list(SCOPE_LABELS), format_func=SCOPE_LABELS.get, horizontal=True)
        name = st.text_input("확인한 사람 이름")
        note = st.text_input("메모 (선택)")
        if st.form_submit_button("저장하기", type="primary"):
            apply_review(
                connection,
                doc["id"],
                category,
                reviewer=name,
                note=note,
                scope=scope,
                vendor_name=doc.get("supplier_name", ""),
                item_name="",
            )
            st.toast("저장했어요.")
            st.rerun()


# ---------------------------------------------------------------- 화면들


def page_home() -> None:
    st.title(APP_NAME)
    st.write("영수증이나 세금계산서를 올리면, 어떤 비용인지(원재료인지, 외주가공비인지 등) 대신 골라드려요.")

    connection = open_db()
    selected = pick_batch(connection, "home")
    documents = load_documents(connection, selected) if selected else []
    connection.close()

    with st.container(horizontal=True):
        st.metric("올린 서류", f"{len(documents)}건", border=True)
        st.metric("확인이 필요한 서류", f"{sum(d['needs_check'] for d in documents)}건", border=True)
        st.metric("담당자가 확인한 서류", f"{sum(bool(d['fixed_category']) for d in documents)}건", border=True)

    st.subheader("이렇게 쓰세요")
    st.markdown(
        "**1. 서류 올리기** — PDF나 사진 파일을 끌어다 놓고 '분류 시작'을 누르세요. 한 번 누를 때마다 한 묶음으로 저장돼요.  \n"
        "**2. 결과 보기** — 올린 시각을 고르면 그때 올린 서류만 보여줘요. 예전에 올린 것도 언제든 다시 볼 수 있어요.  \n"
        "**3. 확인 필요** — 프로그램이 헷갈려한 서류만 모아서 보여줘요. 직접 골라주세요.  \n"
        "**4. 엑셀 받기** — '결과 보기' 화면 아래에서 엑셀 파일로 내려받을 수 있어요."
    )
    st.caption(NOTICE)


def page_upload() -> None:
    st.title("서류 올리기")
    st.write("PDF, JPG, PNG 파일을 아래 칸에 끌어다 놓거나 '찾아보기'를 눌러 고르세요. 여러 개를 한꺼번에 올려도 돼요.")
    st.caption(f"연습용 샘플 파일 위치: {SAMPLE_DIR.parent / 'realistic'}")

    files = st.file_uploader(
        "서류 파일",
        type=["jpg", "jpeg", "png", "pdf"],
        accept_multiple_files=True,
        label_visibility="collapsed",
    )
    if not files:
        return

    st.write(f"{len(files)}개 파일을 골랐어요.")
    if not st.button("분류 시작", type="primary"):
        return

    connection = open_db()
    service = get_service()
    pdf_reader = TextPDFProvider()
    batch = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    results = []
    with st.spinner("서류를 읽고 있어요..."):
        for uploaded in files:
            name = uploaded.name
            data = uploaded.getvalue()
            if not is_supported_file_name(name):
                st.warning(f"{name}: 이 파일 종류는 읽을 수 없어요.")
                continue
            reader = pdf_reader if name.lower().endswith(".pdf") else LocalOCRProvider(fallback=pdf_reader)
            text = reader.extract_text(name, data) or ""
            if not text.strip():
                st.warning(f"{name}: 글자를 읽지 못했어요. '확인 필요'에서 직접 분류해 주세요.")
            extraction, classification = service.analyze(
                name, data, MockOCRProvider({name: text}, default_text=text), questions={}, connection=connection
            )
            document_id = str(uuid.uuid4())
            extraction.file_name = name
            extraction.ocr_text = text
            save_document(connection, document_id, asdict(extraction), status="processed", upload_batch=batch)
            save_original(document_id, name, data)
            save_classification_result(connection, document_id, asdict(classification))
            results.append(
                {
                    "파일 이름": name,
                    "거래처": extraction.supplier_name or "-",
                    "분류": show_category(classification.recommended_category),
                    "프로그램 판단": show_certainty(classification.confidence, classification.recommended_category),
                }
            )
    connection.close()

    st.session_state["last_batch"] = batch
    for page in BATCH_PAGES:
        st.session_state.pop(f"batch_{page}", None)
    if results:
        st.success(f"{show_time(batch)}에 올린 서류 {len(results)}개를 분류했어요. '결과 보기'에서 자세히 확인하세요.")
        st.dataframe(pd.DataFrame(results), hide_index=True)


def page_results() -> None:
    st.title("결과 보기")
    connection = open_db()
    selected = pick_batch(connection, "results")
    documents = load_documents(connection, selected) if selected else []
    if not documents:
        st.write("아직 올린 서류가 없어요. '서류 올리기'에서 먼저 올려주세요.")
        connection.close()
        return

    st.dataframe(documents_table(documents), hide_index=True)
    st.download_button(
        "엑셀로 받기",
        export_to_xlsx(excel_rows(documents)),
        file_name=f"영수증_분류결과_{selected.replace(':', '').replace(' ', '_')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        icon=":material/download:",
    )

    st.subheader("원본 보면서 고치기")
    st.write("서류를 고르면 왼쪽에 원본이 나와요. 분류가 틀렸으면 오른쪽에서 고르고 저장하세요.")
    fix_form(connection, documents, "fix_all")
    connection.close()


def page_check() -> None:
    st.title("확인이 필요한 서류")
    connection = open_db()
    selected = pick_batch(connection, "check")
    documents = [d for d in load_documents(connection, selected) if d["needs_check"]] if selected else []
    if not documents:
        st.write("이때 올린 서류 중에는 확인할 것이 없어요.")
        connection.close()
        return

    st.write(f"프로그램이 어느 쪽인지 헷갈려한 서류가 {len(documents)}건 있어요. 하나씩 골라 왼쪽 원본을 보고 분류를 정해주세요.")
    st.dataframe(documents_table(documents), hide_index=True)
    fix_form(connection, documents, "fix_check")
    connection.close()


def page_vendors() -> None:
    st.title("거래처 등록")
    st.write("자주 거래하는 곳을 등록해 두면, 다음부터 그 거래처 서류는 자동으로 같은 분류가 돼요.")
    connection = open_db()
    with st.form("vendor_form", border=True):
        vendor = st.text_input("거래처 이름", placeholder="예: 가상메탈 주식회사")
        category = st.selectbox("항상 이 분류로", CATEGORIES)
        if st.form_submit_button("등록하기", type="primary"):
            if vendor.strip():
                apply_review(connection, "manual", category, scope="vendor", vendor_name=vendor.strip(), item_name="")
                st.toast(f"'{vendor.strip()}'을(를) {category}(으)로 등록했어요.")
            else:
                st.warning("거래처 이름을 적어주세요.")
    connection.close()


def page_history() -> None:
    st.title("고친 기록")
    st.write("사람이 분류를 바꾸거나 거래처를 등록한 기록이에요. 최근 것이 위에 있어요.")
    connection = open_db()
    reviews = fetch_reviews(connection)
    connection.close()
    if not reviews:
        st.write("아직 기록이 없어요.")
        return
    rows = [
        {
            "언제": r.get("created_at", ""),
            "거래처": r.get("vendor_name", "") or "-",
            "바꾼 분류": r.get("category", ""),
            "범위": "거래처 등록" if r.get("scope") == "vendor" else "이 서류만",
            "확인한 사람": r.get("reviewer", "") or "-",
            "메모": r.get("note", "") or "",
        }
        for r in reviews
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True)


def page_help() -> None:
    st.title("도움말")
    st.subheader("분류 종류")
    st.caption("회계에서는 이것을 '계정과목'이라고 불러요.")
    st.dataframe(
        pd.DataFrame([{"분류": k, "뜻": v} for k, v in CATEGORY_HELP.items()]),
        hide_index=True,
    )
    st.subheader("'확인 필요'는 왜 생기나요?")
    st.write(
        "서류 글씨가 흐리거나, 원재료인지 외주가공비인지 프로그램이 판단하기 어려울 때 생겨요. "
        "틀리게 자동 결정하는 것보다 사람에게 물어보는 게 안전하기 때문이에요."
    )
    st.subheader("주의")
    st.write(NOTICE)
    with st.expander("관리자용: 분류 기준 원본 보기"):
        st.caption(f"파일 위치: {RULES_PATH}")
        st.json(get_service().rules.__dict__, expanded=False)


def main() -> None:
    st.set_page_config(page_title=APP_NAME, page_icon=":material/receipt_long:", layout="wide")
    pages = [
        st.Page(page_home, title="처음 화면", url_path="home", default=True),
        st.Page(page_upload, title="서류 올리기", url_path="upload"),
        st.Page(page_results, title="결과 보기", url_path="results"),
        st.Page(page_check, title="확인 필요", url_path="check"),
        st.Page(page_vendors, title="거래처 등록", url_path="vendors"),
        st.Page(page_history, title="고친 기록", url_path="history"),
        st.Page(page_help, title="도움말", url_path="help"),
    ]
    st.navigation(pages, position="top").run()


if __name__ == "__main__":
    main()
