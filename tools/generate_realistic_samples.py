"""실제 서류와 비슷한 모양의 테스트용 샘플 PDF를 만든다.

- 전자세금계산서 (홈택스 출력 양식 모양)
- 카드 매출전표 (가게에서 받는 좁은 영수증 모양)
- 거래명세표

회사명, 사업자번호, 카드번호, 승인번호는 전부 지어낸 값이다.
모든 서류 구석에 '테스트용 견본' 표시가 들어간다.

사용법:
    python tools/generate_realistic_samples.py

결과:
    data/sample/realistic/*.pdf
    data/sample/realistic/정답표.txt  (각 파일의 원래 정답 분류)
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "data" / "sample" / "realistic"

# 우리 회사 (공급받는자) - 가상
BUYER = {
    "상호": "(주)샘플정공",
    "등록번호": "",  # 아래에서 채움
    "성명": "김대표",
    "사업장": "경기도 안산시 단원구 가상산단로 12",
    "업태": "제조업",
    "종목": "산업기계 제조",
    "이메일": "account@sample-jg.test",
}


def fake_business_number(seed: str) -> str:
    """지어낸 사업자번호. 형식과 검증숫자만 맞춘다."""
    digits = [int(c) for c in f"{int(hashlib.md5(seed.encode()).hexdigest(), 16) % 10**9:09d}"]
    digits[3:5] = [8, 1]  # 법인 구분 형식
    weights = [1, 3, 7, 1, 3, 7, 1, 3, 5]
    total = sum(d * w for d, w in zip(digits, weights)) + (digits[8] * 5) // 10
    check = (10 - total % 10) % 10
    s = "".join(map(str, digits)) + str(check)
    return f"{s[:3]}-{s[3:5]}-{s[5:]}"


def won(n: int) -> str:
    return f"{n:,}"


RED = (0.76, 0.22, 0.17)
BLUE = (0.17, 0.35, 0.63)
RED_FILL = (0.99, 0.94, 0.93)
BLUE_FILL = (0.93, 0.95, 0.99)
INK = (0.13, 0.13, 0.13)
GRAY = (0.6, 0.6, 0.6)
# 맑은 고딕(윈도우 기본 글꼴). 없으면 PDF 내장 한글 글꼴 사용
_WIN_FONTS = Path("C:/Windows/Fonts")
FONT_FILES = {"kr": _WIN_FONTS / "malgun.ttf", "krb": _WIN_FONTS / "malgunbd.ttf"}
if all(f.is_file() for f in FONT_FILES.values()):
    FONTS = {name: pymupdf.Font(fontfile=str(f)) for name, f in FONT_FILES.items()}
else:
    FONT_FILES = {}
    FONTS = {"kr": pymupdf.Font("korea"), "krb": pymupdf.Font("korea")}


def use_fonts(page: pymupdf.Page) -> None:
    for name, f in FONT_FILES.items():
        page.insert_font(fontname=name, fontfile=str(f))


class Sheet:
    """칸을 그리고 글자를 넣는 도구."""

    def __init__(self, page: pymupdf.Page):
        self.page = page
        use_fonts(page)

    def text(self, x: float, y: float, s: str, size: float = 8, color=INK, align: str = "left", width: float = 0, bold: bool = False) -> None:
        name = "krb" if bold else "kr"
        if not FONT_FILES:
            name = "korea"
        w = FONTS["krb" if bold else "kr"].text_length(s, fontsize=size)
        if align == "center":
            x += (width - w) / 2
        elif align == "right":
            x += width - w
        self.page.insert_text((x, y), s, fontname=name, fontsize=size, color=color)

    def cell(self, x0, y0, x1, y1, s: str = "", line=RED, fill=None, size: float = 8, align: str = "left", vertical: bool = False) -> None:
        self.page.draw_rect(pymupdf.Rect(x0, y0, x1, y1), color=line, fill=fill, width=0.7)
        if not s:
            return
        if vertical:  # 세로 글자 (공급자, 공급받는자)
            n = len(s)
            top = (y0 + y1) / 2 - n * (size + 1) / 2 + size
            for i, ch in enumerate(s):
                self.text(x0, top + i * (size + 1), ch, size, align="center", width=x1 - x0)
            return
        lines = s.split("\n")
        top = (y0 + y1) / 2 - len(lines) * (size + 2) / 2 + size
        pad = 3
        for i, ln in enumerate(lines):
            # 칸보다 길면 글자 크기를 줄임
            fs = size
            while FONTS["kr"].text_length(ln, fontsize=fs) > (x1 - x0 - 2 * pad) and fs > 5:
                fs -= 0.5
            self.text(x0 + pad, top + i * (size + 2), ln, fs, align=align, width=x1 - x0 - 2 * pad)

    def watermark(self, x: float, y: float, width: float) -> None:
        self.text(x, y, "테스트용 견본 · 실제 거래 서류 아님", 7, GRAY, align="right", width=width)


def draw_party(sh: Sheet, x0: float, x1: float, y: float, title: str, p: dict, line, fill) -> float:
    h = 20
    xl, xv = x0 + 16, x0 + 58
    xn = xv + (x1 - xv) * 0.55
    sh.cell(x0, y, xl, y + 5 * h, title, line, fill, size=8, vertical=True)
    rows = [
        ("등록번호", p["등록번호"], None, None),
        ("상호\n(법인명)", p["상호"], "성명", p["성명"]),
        ("사업장", p["사업장"], None, None),
        ("업태", p["업태"], "종목", p["종목"]),
        ("이메일", p["이메일"], None, None),
    ]
    for i, (label, value, label2, value2) in enumerate(rows):
        top, bot = y + i * h, y + (i + 1) * h
        sh.cell(xl, top, xv, bot, label, line, fill, size=7, align="center")
        if label2:
            sh.cell(xv, top, xn, bot, value, line, size=8.5 if i == 1 else 8)
            sh.cell(xn, top, xn + 26, bot, label2, line, fill, size=7, align="center")
            sh.cell(xn + 26, top, x1, bot, value2, line)
        else:
            sh.cell(xv, top, x1, bot, value, line, size=9 if i == 0 else 8)
    return y + 5 * h


def draw_tax_invoice(page: pymupdf.Page, doc: dict) -> None:
    sh = Sheet(page)
    L, R = 30, 565
    M = (L + R) / 2
    supply = sum(i["qty"] * i["price"] for i in doc["items"])
    vat = supply // 10
    y_, m_, d_ = doc["date"].split("-")

    sh.watermark(L, 24, R - L)
    # 제목 줄
    sh.cell(L, 30, 345, 66, line=RED)
    sh.text(L, 56, "전자세금계산서", 20, RED, align="center", width=315, bold=True)
    sh.cell(345, 30, 410, 66, "승인번호", RED, RED_FILL, size=8, align="center")
    sh.cell(410, 30, R, 66, doc["approval"], RED, size=8, align="center")
    # 공급자 / 공급받는자
    y = draw_party(sh, L, M, 66, "공급자", doc["seller"], RED, RED_FILL)
    draw_party(sh, M, R, 66, "공급받는자", BUYER, BLUE, BLUE_FILL)
    # 작성일자 / 공급가액 / 세액
    cols = [L, 120, 230, 320, R]
    for (a, b), label in zip(zip(cols, cols[1:]), ["작성일자", "공급가액", "세액", "수정사유"]):
        sh.cell(a, y, b, y + 16, label, RED, RED_FILL, size=7.5, align="center")
    vals = [f"{y_}/{m_}/{d_}", f"{supply:,}", f"{vat:,}", ""]
    for (a, b), v, al in zip(zip(cols, cols[1:]), vals, ["center", "right", "right", "left"]):
        sh.cell(a, y + 16, b, y + 34, v, RED, size=8.5, align=al)
    y += 34
    sh.cell(L, y, 120, y + 18, "비고", RED, RED_FILL, size=7.5, align="center")
    sh.cell(120, y, R, y + 18, doc.get("note", ""), RED)
    y += 18
    # 품목
    cols = [L, 50, 70, 215, 285, 320, 380, 450, 510, R]
    heads = ["월", "일", "품목", "규격", "수량", "단가", "공급가액", "세액", "비고"]
    for (a, b), hd in zip(zip(cols, cols[1:]), heads):
        sh.cell(a, y, b, y + 16, hd, RED, RED_FILL, size=7.5, align="center")
    y += 16
    for n in range(4):
        it = doc["items"][n] if n < len(doc["items"]) else None
        if it:
            amt = it["qty"] * it["price"]
            vals = [str(int(m_)), str(int(d_)), it["name"], it.get("spec", ""), f"{it['qty']:,}", f"{it['price']:,}", f"{amt:,}", f"{amt // 10:,}", ""]
            aligns = ["center", "center", "left", "center", "right", "right", "right", "right", "left"]
        else:
            vals, aligns = [""] * 9, ["left"] * 9
        for (a, b), v, al in zip(zip(cols, cols[1:]), vals, aligns):
            sh.cell(a, y, b, y + 20, v, RED, align=al)
        y += 20
    # 합계
    cols = [L, 130, 205, 280, 355, 450, R]
    for (a, b), hd in zip(zip(cols, cols[1:]), ["합계금액", "현금", "수표", "어음", "외상미수금"]):
        sh.cell(a, y, b, y + 16, hd, RED, RED_FILL, size=7.5, align="center")
    for (a, b), v in zip(zip(cols, cols[1:]), [f"{supply + vat:,}", "", "", "", f"{supply + vat:,}"]):
        sh.cell(a, y + 16, b, y + 34, v, RED, size=8.5, align="right")
    sh.cell(450, y, R, y + 34, "이 금액을 (청구) 함", RED, size=8.5, align="center")


def draw_statement(page: pymupdf.Page, doc: dict) -> None:
    sh = Sheet(page)
    L, R = 30, 565
    s = doc["seller"]
    supply = sum(i["qty"] * i["price"] for i in doc["items"])
    vat = supply // 10
    y_, m_, d_ = doc["date"].split("-")
    line, fill = INK, (0.95, 0.95, 0.95)

    sh.watermark(L, 24, R - L)
    sh.text(L, 62, "거 래 명 세 표", 22, INK, align="center", width=R - L, bold=True)
    sh.text(L, 78, "(공급받는자 보관용)", 8, INK, align="center", width=R - L)
    # 왼쪽: 받는 쪽
    sh.text(L, 110, f"{y_}년 {int(m_)}월 {int(d_)}일", 9)
    sh.text(L, 135, f"{BUYER['상호']}  귀하", 13)
    page.draw_line((L, 140), (260, 140), color=INK, width=0.8)
    sh.text(L, 158, "아래와 같이 계산합니다.", 8.5)
    sh.text(L, 180, f"합계금액:  ₩{supply + vat:,}  (VAT 포함)", 10)
    # 오른쪽: 공급자 칸
    x0, h = 280, 22
    sh.cell(x0, 96, x0 + 16, 96 + 4 * h, "공급자", line, fill, vertical=True)
    xl, xv, xn = x0 + 16, x0 + 60, x0 + 175
    rows = [("등록번호", s["등록번호"], None, None), ("상호", s["상호"], "성명", s["성명"]), ("주소", s["사업장"], None, None), ("업태", s["업태"], "종목", s["종목"])]
    for i, (lab, val, lab2, val2) in enumerate(rows):
        t, b = 96 + i * h, 96 + (i + 1) * h
        sh.cell(xl, t, xv, b, lab, line, fill, size=7.5, align="center")
        if lab2:
            sh.cell(xv, t, xn, b, val, line)
            sh.cell(xn, t, xn + 26, b, lab2, line, fill, size=7.5, align="center")
            sh.cell(xn + 26, t, R, b, val2, line)
        else:
            sh.cell(xv, t, R, b, val, line)
    # 품목 표
    y = 200
    cols = [L, 55, 225, 310, 350, 420, 500, R]
    for (a, b), hd in zip(zip(cols, cols[1:]), ["No", "품목", "규격", "수량", "단가", "공급가액", "세액"]):
        sh.cell(a, y, b, y + 18, hd, line, fill, size=8, align="center")
    y += 18
    for n in range(10):
        it = doc["items"][n] if n < len(doc["items"]) else None
        if it:
            amt = it["qty"] * it["price"]
            vals = [str(n + 1), it["name"], it.get("spec", ""), f"{it['qty']:,}", f"{it['price']:,}", f"{amt:,}", f"{amt // 10:,}"]
        else:
            vals = [""] * 7
        for (a, b), v, al in zip(zip(cols, cols[1:]), vals, ["center", "left", "center", "right", "right", "right", "right"]):
            sh.cell(a, y, b, y + 20, v, line, align=al)
        y += 20
    sh.cell(L, y, 420, y + 20, "합  계", line, fill, size=9, align="center")
    sh.cell(420, y, 500, y + 20, f"{supply:,}", line, align="right")
    sh.cell(500, y, R, y + 20, f"{vat:,}", line, align="right")
    y += 40
    sh.text(L, y, f"비고: {doc.get('note', '')}", 8.5)
    sh.text(380, y + 30, "인수자:                      (인)", 9)


def draw_card_receipt(page: pymupdf.Page, doc: dict) -> None:
    sh = Sheet(page)
    L, R = 14, page.rect.width - 14
    W = R - L
    s = doc["seller"]
    total = sum(i["qty"] * i["price"] for i in doc["items"])  # 카드 영수증은 부가세 포함 가격
    supply = round(total / 1.1)
    vat = total - supply

    def dashed(y):
        page.draw_line((L, y), (R, y), color=INK, width=0.5, dashes="[2 2] 0")

    def pair(y, a, b, size=7.5):
        sh.text(L, y, a, size)
        sh.text(L, y, b, size, align="right", width=W)

    y = 26
    sh.text(L, y, "카드매출전표", 12, align="center", width=W, bold=True)
    sh.text(L, y + 12, "[고객용]", 7, align="center", width=W)
    y += 30
    for ln in [f"가맹점명: {s['상호']}", f"사업자번호: {s['등록번호']}", f"대표자: {s['성명']}   TEL: {s.get('전화', '')}", f"주소: {s['사업장']}"]:
        sh.text(L, y, ln, 7)
        y += 10
    y += 2
    dashed(y)
    y += 11
    sh.text(L, y, "상품명", 7.5)
    sh.text(L + W * 0.62, y, "수량", 7.5)
    sh.text(L, y, "금액", 7.5, align="right", width=W)
    y += 5
    dashed(y)
    y += 11
    for it in doc["items"]:
        sh.text(L, y, it["name"], 7.5)
        sh.text(L + W * 0.62, y, str(it["qty"]), 7.5)
        sh.text(L, y, f"{it['qty'] * it['price']:,}", 7.5, align="right", width=W)
        y += 11
    dashed(y - 4)
    y += 7
    pair(y, "과세물품가액", f"{supply:,}")
    pair(y + 11, "부가세", f"{vat:,}")
    sh.text(L, y + 24, "합계", 10, bold=True)
    sh.text(L, y + 24, f"{total:,}", 10, align="right", width=W, bold=True)
    y += 32
    dashed(y)
    y += 11
    for a, b in [("카드종류", doc["card"]), ("카드번호", doc["card_no"]), ("할부", "일시불"), ("승인번호", doc["approval"]),
                 ("거래일시", f"{doc['date'].replace('-', '/')} {doc.get('time', '14:32:07')}")]:
        pair(y, a, b)
        y += 11
    dashed(y - 4)
    sh.text(L, y + 8, "감사합니다. 또 오세요!", 7.5, align="center", width=W)
    sh.watermark(L, y + 24, W)


def seller(name: str, ceo: str, addr: str, biz: str, item: str, phone: str = "031-000-0000") -> dict:
    return {
        "상호": name,
        "등록번호": fake_business_number(name),
        "성명": ceo,
        "사업장": addr,
        "업태": biz,
        "종목": item,
        "이메일": "tax@" + "vendor.test",
        "전화": phone,
    }


DOCUMENTS = [
    {
        "file": "01_전자세금계산서_대성금속.pdf",
        "kind": "tax",
        "answer": "원재료",
        "date": "2026-01-02",
        "approval": "20260102-41000012-58c3a1f0",
        "seller": seller("(주)대성금속", "박철수", "경기도 시흥시 정왕동 가상로 101", "도매", "비철금속"),
        "items": [
            {"name": "알루미늄 판재 6061-T6", "spec": "3T×1219×2438", "qty": 20, "price": 85000},
            {"name": "알루미늄 환봉", "spec": "Ø50×3000", "qty": 10, "price": 42000},
        ],
    },
    {
        "file": "02_전자세금계산서_정밀가공테크.pdf",
        "kind": "tax",
        "answer": "외주가공비",
        "date": "2026-01-05",
        "approval": "20260105-41000087-9d2e44b1",
        "seller": seller("정밀가공테크(주)", "이정민", "경기도 안산시 단원구 가상공단1로 45", "제조업", "금속가공"),
        "note": "당사 지급 소재 사용(사급)",
        "items": [
            {"name": "브라켓 CNC 밀링 임가공", "spec": "SG-BR-201", "qty": 300, "price": 3500},
            {"name": "샤프트 선반 가공", "spec": "SG-SH-110", "qty": 150, "price": 4800},
        ],
    },
    {
        "file": "03_카드영수증_오피스문구.pdf",
        "kind": "card",
        "answer": "소모품비",
        "date": "2026-01-05",
        "approval": "30817265",
        "card": "가상카드",
        "card_no": "9410-12**-****-3307",
        "seller": seller("오피스문구 안산점", "최문구", "경기도 안산시 단원구 가상중앙대로 300", "소매", "문구"),
        "items": [
            {"name": "A4 복사용지 2500매", "qty": 4, "price": 24900},
            {"name": "볼펜 12입", "qty": 2, "price": 6500},
            {"name": "레이저 토너 검정", "qty": 1, "price": 68000},
        ],
    },
    {
        "file": "04_전자세금계산서_한빛로지스.pdf",
        "kind": "tax",
        "answer": "운반비",
        "date": "2026-01-08",
        "approval": "20260108-41000143-0b7f6c2a",
        "seller": seller("한빛로지스(주)", "정운송", "경기도 평택시 포승읍 가상항만로 7", "운수업", "화물운송"),
        "items": [
            {"name": "5톤 화물 운송료", "spec": "안산→평택", "qty": 3, "price": 180000},
            {"name": "상하차비", "spec": "", "qty": 3, "price": 30000},
        ],
    },
    {
        "file": "05_거래명세표_동아스틸.pdf",
        "kind": "statement",
        "answer": "원재료",
        "date": "2026-01-08",
        "seller": seller("동아스틸", "한강철", "인천광역시 서구 가상철강로 55", "도소매", "철강재"),
        "items": [
            {"name": "SS400 철판", "spec": "6T×1500×3000", "qty": 8, "price": 265000},
            {"name": "STS304 스테인리스 판", "spec": "2T×1219×2438", "qty": 5, "price": 310000},
            {"name": "육각볼트 M10", "spec": "M10×40", "qty": 500, "price": 120},
        ],
    },
    {
        "file": "06_카드영수증_가상공구상사.pdf",
        "kind": "card",
        "answer": "수선비",
        "date": "2026-01-12",
        "approval": "71625503",
        "card": "가상카드",
        "card_no": "5327-88**-****-1021",
        "seller": seller("가상공구상사", "오수리", "경기도 안산시 상록구 가상공구길 9", "서비스", "기계수리"),
        "items": [
            {"name": "유압프레스 실린더 수리", "qty": 1, "price": 450000},
            {"name": "출장비", "qty": 1, "price": 50000},
        ],
    },
    {
        "file": "07_전자세금계산서_복합제조파트너.pdf",
        "kind": "tax",
        "answer": "확인 필요 (재료+가공이 섞임)",
        "date": "2026-01-12",
        "approval": "20260112-41000276-c41a88d9",
        "seller": seller("복합제조파트너(주)", "윤복합", "충청남도 아산시 가상산단로 230", "제조업", "판금, 금속가공"),
        "note": "자재 포함 일괄 가공",
        "items": [
            {"name": "커버 판금 제작(자재포함)", "spec": "SG-CV-07", "qty": 100, "price": 23000},
            {"name": "분체 도장", "spec": "회색", "qty": 100, "price": 4500},
        ],
    },
    {
        "file": "08_카드영수증_가상가구몰.pdf",
        "kind": "card",
        "answer": "비품",
        "date": "2026-01-15",
        "approval": "50021984",
        "card": "가상카드",
        "card_no": "9410-12**-****-3307",
        "seller": seller("가상가구몰", "장의자", "서울특별시 금천구 가상디지털로 77", "소매", "가구"),
        "items": [
            {"name": "사무용 의자 메쉬형", "qty": 2, "price": 189000},
            {"name": "사무용 책상 1400", "qty": 1, "price": 235000},
        ],
    },
]


def render(doc: dict, path: Path) -> None:
    pdf = pymupdf.open()
    if doc["kind"] == "card":
        page = pdf.new_page(width=230, height=60 + 11 * len(doc["items"]) + 230)
        draw_card_receipt(page, doc)
    elif doc["kind"] == "tax":
        draw_tax_invoice(pdf.new_page(), doc)  # A4
    else:
        draw_statement(pdf.new_page(), doc)
    pdf.subset_fonts()
    pdf.save(str(path), garbage=4, deflate=True, clean=True)
    pdf.close()


def main() -> int:
    BUYER["등록번호"] = fake_business_number(BUYER["상호"])
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    answers = ["파일 이름 → 원래 정답 분류", ""]
    for doc in DOCUMENTS:
        render(doc, OUTPUT_DIR / doc["file"])
        answers.append(f"{doc['file']}  →  {doc['answer']}   (매입 날짜: {doc['date']})")
        print(f"[OK] {doc['file']}")
    (OUTPUT_DIR / "정답표.txt").write_text("\n".join(answers) + "\n", encoding="utf-8")
    print(f"\n{len(DOCUMENTS)}개 샘플을 {OUTPUT_DIR}에 만들었습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
