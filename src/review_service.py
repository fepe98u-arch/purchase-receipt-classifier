from __future__ import annotations

from .database import save_review, upsert_vendor_item_rule, upsert_vendor_rule


def apply_review(connection, document_id: str, category: str, reviewer: str = "", note: str = "", scope: str = "one-time", vendor_name: str = "", item_name: str = "") -> None:
    save_review(connection, document_id, category, reviewer=reviewer, note=note, scope=scope, vendor_name=vendor_name, item_name=item_name)
    if scope == "vendor":
        upsert_vendor_rule(connection, vendor_name, category, note=note)
    elif scope == "vendor_item":
        upsert_vendor_item_rule(connection, vendor_name, item_name, category, note=note)
