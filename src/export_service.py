from __future__ import annotations

from io import BytesIO
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile
from xml.sax.saxutils import escape


HEADERS = [
    "문서 ID",
    "파일명",
    "문서 유형",
    "공급자",
    "공급자 사업자등록번호",
    "작성일",
    "품목",
    "규격",
    "수량",
    "단가",
    "공급가액",
    "부가세",
    "합계금액",
    "추천 계정과목",
    "추천 신뢰도",
    "추천 근거",
    "사용자 확정 계정과목",
    "사용자 검토의견",
    "검토자",
    "검토일",
    "처리 상태",
]


def _column_name(index: int) -> str:
    name = ""
    while index >= 0:
        index, remainder = divmod(index, 26)
        name = chr(65 + remainder) + name
        index -= 1
    return name


def _cell_xml(cell_ref: str, value: Any) -> str:
    if value is None:
        value = ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{cell_ref}"><v>{value}</v></c>'
    return f'<c r="{cell_ref}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>'


def export_to_xlsx(rows: list[dict[str, Any]], headers: list[str] | None = None) -> bytes:
    # 칸 이름은 넘겨받은 자료의 칸 이름을 그대로 씀 (없으면 기본 칸 목록)
    headers = headers or (list(rows[0].keys()) if rows else HEADERS)
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            """
            <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
              <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
              <Default Extension="xml" ContentType="application/xml"/>
              <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
              <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
              <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
            </Types>
            """.strip(),
        )
        archive.writestr(
            "_rels/.rels",
            """
            <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
              <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
            </Relationships>
            """.strip(),
        )
        archive.writestr(
            "xl/workbook.xml",
            """
            <workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
                      xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
              <sheets>
                <sheet name="Results" sheetId="1" r:id="rId1"/>
              </sheets>
            </workbook>
            """.strip(),
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            """
            <Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
              <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
              <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
            </Relationships>
            """.strip(),
        )
        archive.writestr(
            "xl/styles.xml",
            """
            <styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
              <fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>
              <fills count="1"><fill><patternFill patternType="none"/></fill></fills>
              <borders count="1"><border/></borders>
              <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
              <cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>
            </styleSheet>
            """.strip(),
        )

        row_xml = []
        all_rows = [dict(zip(headers, headers))] + rows
        for row_index, row in enumerate(all_rows, start=1):
            cells = []
            for column_index, header in enumerate(headers):
                cell_ref = f"{_column_name(column_index)}{row_index}"
                cells.append(_cell_xml(cell_ref, row.get(header, "")))
            row_xml.append(f"<row r=\"{row_index}\">{''.join(cells)}</row>")

        sheet_xml = f"""
        <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
          <sheetData>{''.join(row_xml)}</sheetData>
        </worksheet>
        """.strip()
        archive.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return output.getvalue()
