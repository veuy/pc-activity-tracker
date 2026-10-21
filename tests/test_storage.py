import pytest

from tracker import storage


def test_session_lifecycle(tmp_path):
    db = str(tmp_path / "test.db")
    storage.init_db(db)
    sid = storage.start_session("Code.exe", "main.py", started_at=1000.0, db_path=db)
    result = storage.end_session(sid, ended_at=1360.0, db_path=db)
    assert result["duration_seconds"] == 360.0
    sessions = storage.get_sessions(db_path=db)
    assert len(sessions) == 1
    assert sessions[0]["app_name"] == "Code.exe"
    assert sessions[0]["date"] != ""


def test_delete_and_cleanup(tmp_path):
    db = str(tmp_path / "test.db")
    storage.init_db(db)
    sid = storage.start_session("A.exe", "", started_at=1000.0, db_path=db)
    storage.delete_session(sid, db_path=db)
    assert storage.get_sessions(db_path=db) == []

    # An open (un-ended) session should be removed by cleanup.
    storage.start_session("B.exe", "", started_at=2000.0, db_path=db)
    storage.cleanup_open_sessions(db)
    assert storage.get_sessions(db_path=db) == []


def test_date_filter(tmp_path):
    db = str(tmp_path / "test.db")
    storage.init_db(db)
    s1 = storage.start_session("A.exe", "", started_at=1000.0, date="2026-10-19", db_path=db)
    storage.end_session(s1, ended_at=1100.0, db_path=db)
    s2 = storage.start_session("B.exe", "", started_at=1000.0, date="2026-10-20", db_path=db)
    storage.end_session(s2, ended_at=1100.0, db_path=db)

    result = storage.get_sessions("2026-10-20", "2026-10-20", db)
    assert len(result) == 1
    assert result[0]["app_name"] == "B.exe"
