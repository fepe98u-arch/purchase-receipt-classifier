"""Generate uploadable sample PDF files from data/sample/sample_documents.json.

Each scenario in the JSON only holds raw OCR-equivalent text, which is useful
for unit tests but cannot be uploaded through the Streamlit "증빙 업로드"
screen (it only accepts jpg/jpeg/png/pdf). This tool renders each scenario's
text into a real PDF so it can be uploaded and run through the full
extraction -> classification pipeline for manual testing.

Usage:
    python tools/generate_sample_pdfs.py
"""

from __future__ import annotations

import json
import re
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLES_PATH = ROOT / "data" / "sample" / "sample_documents.json"
OUTPUT_DIR = ROOT / "data" / "sample" / "documents"


def _safe_slug(value: str) -> str:
    slug = re.sub(r"[^0-9A-Za-z가-힣]+", "_", value).strip("_")
    return slug or "sample"


def _render_pdf(text: str, output_path: Path) -> None:
    import fitz  # type: ignore

    html = "<p style='font-size:11px; line-height:1.6;'>" + escape(text).replace("\n", "<br>") + "</p>"
    document = fitz.open()
    page = document.new_page()
    page.insert_htmlbox(fitz.Rect(50, 50, 545, 780), html)
    document.subset_fonts()
    document.save(str(output_path), garbage=4, deflate=True, clean=True)
    document.close()


def main() -> int:
    try:
        import fitz  # noqa: F401
    except ImportError:
        print("[FAIL] pymupdf가 설치되어 있지 않습니다. `pip install pymupdf` 후 다시 실행하세요.")
        return 1

    samples = json.loads(SAMPLES_PATH.read_text(encoding="utf-8"))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for sample in samples:
        category_slug = _safe_slug(sample.get("expected_category", ""))
        supplier_slug = _safe_slug(sample.get("supplier", ""))
        file_name = f"{sample['id']}_{supplier_slug}_{category_slug}.pdf"
        output_path = OUTPUT_DIR / file_name
        _render_pdf(sample["text"], output_path)
        print(f"[OK] {file_name}")

    print(f"\n총 {len(samples)}개 샘플 PDF를 {OUTPUT_DIR.relative_to(ROOT)}에 생성했습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
