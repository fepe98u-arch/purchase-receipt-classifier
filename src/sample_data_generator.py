from __future__ import annotations

import json
from pathlib import Path


SAMPLE_PATH = Path("data/sample/sample_documents.json")


def load_sample_documents(path: str | Path = SAMPLE_PATH) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))
