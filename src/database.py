from __future__ import annotations

from datetime import datetime
import json
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path("purchase_classifier.db")


def get_connection(db_path: str | Path = DB_PATH) -> sqlite3.Connection:
    connection = sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    return connection


def init_db(db_path: str | Path = DB_PATH) -> None:
    connection = get_connection(db_path)
    cursor = connection.cursor()
    cursor.executescript(
        """
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            file_name TEXT,
            document_type TEXT,
            supplier_name TEXT,
            supplier_business_number TEXT,
            recipient_name TEXT,
            recipient_business_number TEXT,
            issue_date TEXT,
            approval_number TEXT,
            ocr_text TEXT,
            status TEXT,
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS document_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id TEXT,
            item_index INTEGER,
            item_json TEXT,
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS extracted_fields (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id TEXT,
            fields_json TEXT,
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS classification_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id TEXT,
            result_json TEXT,
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS classification_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule_scope TEXT,
            vendor_name TEXT,
            item_name TEXT,
            category TEXT,
            note TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS vendors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vendor_name TEXT UNIQUE,
            default_category TEXT,
            note TEXT,
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS user_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id TEXT,
            category TEXT,
            reviewer TEXT,
            note TEXT,
            scope TEXT,
            vendor_name TEXT,
            item_name TEXT,
            created_at TEXT,
            updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS processing_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id TEXT,
            level TEXT,
            message TEXT,
            created_at TEXT
        );
        """
    )
    # 예전 DB에 '올린 묶음' 칸이 없으면 추가 (기존 자료는 그대로 유지)
    columns = {row[1] for row in cursor.execute("PRAGMA table_info(documents)").fetchall()}
    if "upload_batch" not in columns:
        cursor.execute("ALTER TABLE documents ADD COLUMN upload_batch TEXT")
    connection.commit()
    connection.close()


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def save_document(connection: sqlite3.Connection, document_id: str, extraction: dict[str, Any], status: str = "processed", upload_batch: str = "") -> None:
    current = now()
    connection.execute(
        """
        INSERT OR REPLACE INTO documents (
            id, file_name, document_type, supplier_name, supplier_business_number,
            recipient_name, recipient_business_number, issue_date, approval_number,
            ocr_text, status, upload_batch, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE((SELECT created_at FROM documents WHERE id = ?), ?), ?)
        """,
        (
            document_id,
            extraction.get("file_name", ""),
            extraction.get("document_type", ""),
            extraction.get("supplier_name", ""),
            extraction.get("supplier_business_number", ""),
            extraction.get("recipient_name", ""),
            extraction.get("recipient_business_number", ""),
            extraction.get("issue_date", ""),
            extraction.get("approval_number", ""),
            extraction.get("ocr_text", ""),
            status,
            upload_batch or current,
            document_id,
            current,
            current,
        ),
    )
    connection.execute("DELETE FROM document_items WHERE document_id = ?", (document_id,))
    for index, item in enumerate(extraction.get("items", [])):
        connection.execute(
            """
            INSERT INTO document_items (document_id, item_index, item_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (document_id, index, json.dumps(item, ensure_ascii=False), current, current),
        )
    connection.execute("DELETE FROM extracted_fields WHERE document_id = ?", (document_id,))
    connection.execute(
        "INSERT INTO extracted_fields (document_id, fields_json, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (document_id, json.dumps(extraction, ensure_ascii=False), current, current),
    )
    connection.commit()


def save_classification_result(connection: sqlite3.Connection, document_id: str, result: dict[str, Any]) -> None:
    current = now()
    connection.execute("DELETE FROM classification_results WHERE document_id = ?", (document_id,))
    connection.execute(
        "INSERT INTO classification_results (document_id, result_json, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (document_id, json.dumps(result, ensure_ascii=False), current, current),
    )
    connection.commit()


def save_review(connection: sqlite3.Connection, document_id: str, category: str, reviewer: str = "", note: str = "", scope: str = "one-time", vendor_name: str = "", item_name: str = "") -> None:
    current = now()
    connection.execute(
        """
        INSERT INTO user_reviews (document_id, category, reviewer, note, scope, vendor_name, item_name, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (document_id, category, reviewer, note, scope, vendor_name, item_name, current, current),
    )
    connection.commit()


def upsert_vendor_rule(connection: sqlite3.Connection, vendor_name: str, category: str, note: str = "") -> None:
    current = now()
    connection.execute(
        """
        INSERT INTO vendors (vendor_name, default_category, note, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(vendor_name) DO UPDATE SET
            default_category = excluded.default_category,
            note = excluded.note,
            updated_at = excluded.updated_at
        """,
        (vendor_name, category, note, current, current),
    )
    connection.commit()


def upsert_vendor_item_rule(connection: sqlite3.Connection, vendor_name: str, item_name: str, category: str, note: str = "") -> None:
    current = now()
    connection.execute(
        """
        INSERT INTO classification_rules (rule_scope, vendor_name, item_name, category, note, is_active, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 1, ?, ?)
        """,
        ("vendor_item", vendor_name, item_name, category, note, current, current),
    )
    connection.commit()


def list_documents(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
    return [dict(row) for row in rows]


# 한 번에 올린 서류 묶음 = 올린 시각. 예전 자료는 올린 시각(분 단위)으로 묶음
BATCH_SQL = "COALESCE(NULLIF(d.upload_batch, ''), substr(d.created_at, 1, 16))"


def list_upload_batches(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    """올린 묶음 목록 (최근 것이 먼저). 각 묶음의 서류 수 포함."""
    rows = connection.execute(
        f"SELECT {BATCH_SQL} AS batch, COUNT(*) AS count FROM documents d GROUP BY batch ORDER BY batch DESC"
    ).fetchall()
    return [{"batch": row["batch"], "count": row["count"]} for row in rows if row["batch"]]


def list_documents_with_classification(connection: sqlite3.Connection, upload_batch: str | None = None) -> list[dict[str, Any]]:
    query = f"""
        SELECT d.*, {BATCH_SQL} AS batch_resolved, c.result_json
        FROM documents d
        LEFT JOIN classification_results c ON c.document_id = d.id
    """
    params: list[Any] = []
    if upload_batch:
        query += f" WHERE {BATCH_SQL} = ?"
        params.append(upload_batch)
    query += " ORDER BY d.created_at DESC"
    rows = connection.execute(query, params).fetchall()
    documents = []
    for row in rows:
        doc = dict(row)
        doc["upload_batch"] = doc.pop("batch_resolved", "")
        result_json = doc.pop("result_json", None)
        result = json.loads(result_json) if result_json else {}
        recommended_category = result.get("recommended_category", "")
        doc["recommended_category"] = recommended_category
        doc["confidence"] = result.get("confidence", "")
        doc["reasons"] = result.get("reasons", [])
        doc["needs_manual_review"] = recommended_category == "수동 검토 필요"
        documents.append(doc)
    return documents


def get_history(connection: sqlite3.Connection, supplier_name: str, item_name: str | None = None) -> list[dict[str, Any]]:
    query = "SELECT d.supplier_name, r.result_json FROM documents d JOIN classification_results r ON d.id = r.document_id WHERE d.supplier_name = ?"
    params: list[Any] = [supplier_name]
    if item_name:
        query += " AND d.id IN (SELECT document_id FROM document_items WHERE item_json LIKE ?)"
        params.append(f"%{item_name}%")
    rows = connection.execute(query, params).fetchall()
    history = []
    for row in rows:
        try:
            result = json.loads(row["result_json"])
        except Exception:
            result = {}
        history.append({"supplier_name": row["supplier_name"], "confirmed_category": result.get("user_confirmed_category") or result.get("recommended_category", "")})
    return history


def get_dashboard_stats(connection: sqlite3.Connection) -> dict[str, Any]:
    documents = connection.execute("SELECT COUNT(*) AS count FROM documents").fetchone()["count"]
    manual = connection.execute("SELECT COUNT(*) AS count FROM classification_results WHERE result_json LIKE '%수동 검토 필요%'").fetchone()["count"]
    reviews = connection.execute("SELECT COUNT(*) AS count FROM user_reviews").fetchone()["count"]
    return {"documents": documents, "manual": manual, "reviews": reviews}


def fetch_reviews(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute("SELECT * FROM user_reviews ORDER BY created_at DESC").fetchall()
    return [dict(row) for row in rows]


def get_active_vendor_rules(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT vendor_name, default_category FROM vendors WHERE default_category IS NOT NULL AND default_category != ''"
    ).fetchall()
    return [{"vendor": row["vendor_name"], "category": row["default_category"]} for row in rows]


def get_active_vendor_item_rules(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute(
        "SELECT vendor_name, item_name, category FROM classification_rules WHERE rule_scope = 'vendor_item' AND is_active = 1"
    ).fetchall()
    return [{"vendor": row["vendor_name"], "item": row["item_name"], "category": row["category"]} for row in rows]
