from zipfile import ZipFile

from src.export_service import export_to_xlsx


def test_export_to_xlsx_contains_headers_and_rows() -> None:
    data = [
        {
            "문서 ID": "doc-1",
            "파일명": "sample.pdf",
            "문서 유형": "세금계산서",
            "공급자": "가상메탈 주식회사",
            "공급자 사업자등록번호": "",
            "작성일": "2026-07-23",
            "품목": "알루미늄 판재",
            "규격": "",
            "수량": "10",
            "단가": "100,000",
            "공급가액": "1,000,000",
            "부가세": "100,000",
            "합계금액": "1,100,000",
            "추천 계정과목": "원재료",
            "추천 신뢰도": 95,
            "추천 근거": "알루미늄",
            "사용자 확정 계정과목": "",
            "사용자 검토의견": "",
            "검토자": "",
            "검토일": "",
            "처리 상태": "processed",
        }
    ]
    bytes_data = export_to_xlsx(data)
    with ZipFile(__import__("io").BytesIO(bytes_data)) as archive:
        names = set(archive.namelist())
        assert "xl/workbook.xml" in names
        assert "xl/worksheets/sheet1.xml" in names
        sheet_xml = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "가상메탈 주식회사" in sheet_xml
        assert "추천 계정과목" in sheet_xml
