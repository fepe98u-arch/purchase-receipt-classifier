from __future__ import annotations

from src.database import get_connection, init_db, list_documents_with_classification, list_upload_batches, save_document


def test_documents_are_separated_by_upload_time(tmp_path) -> None:
    db_path = tmp_path / "test.db"
    init_db(db_path)
    connection = get_connection(db_path)
    # 같은 날 10:50 에 1건, 10:55 에 2건 올림
    save_document(connection, "a", {"file_name": "a.pdf"}, upload_batch="2026-01-05 10:50:03")
    save_document(connection, "b", {"file_name": "b.pdf"}, upload_batch="2026-01-05 10:55:41")
    save_document(connection, "c", {"file_name": "c.pdf"}, upload_batch="2026-01-05 10:55:41")

    assert list_upload_batches(connection) == [
        {"batch": "2026-01-05 10:55:41", "count": 2},
        {"batch": "2026-01-05 10:50:03", "count": 1},
    ]
    assert [d["file_name"] for d in list_documents_with_classification(connection, "2026-01-05 10:50:03")] == ["a.pdf"]
    assert len(list_documents_with_classification(connection, "2026-01-05 10:55:41")) == 2
    assert len(list_documents_with_classification(connection)) == 3
    connection.close()


def test_old_database_is_grouped_by_upload_minute(tmp_path) -> None:
    db_path = tmp_path / "old.db"
    connection = get_connection(db_path)
    connection.execute("CREATE TABLE documents (id TEXT PRIMARY KEY, file_name TEXT, created_at TEXT)")
    connection.execute("INSERT INTO documents VALUES ('x', 'old.pdf', '2026-08-13 10:00:12')")
    connection.execute("INSERT INTO documents VALUES ('y', 'old2.pdf', '2026-08-13 10:00:40')")
    connection.commit()
    connection.close()

    init_db(db_path)
    connection = get_connection(db_path)
    assert list_upload_batches(connection) == [{"batch": "2026-08-13 10:00", "count": 2}]
    connection.close()
