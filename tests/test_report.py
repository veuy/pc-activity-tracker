import pytest

from tracker import report, storage


def _seed(db):
    storage.init_db(db)
    s = storage.start_session("Code.exe", "a", started_at=1000.0, date="2026-10-20", db_path=db)
    storage.end_session(s, ended_at=1360.0, db_path=db)  # 360s
    s = storage.start_session("Chrome.exe", "b", started_at=2000.0, date="2026-10-20", db_path=db)
    storage.end_session(s, ended_at=2180.0, db_path=db)  # 180s
    s = storage.start_session("Code.exe", "c", started_at=3000.0, date="2026-10-20", db_path=db)
    storage.end_session(s, ended_at=3120.0, db_path=db)  # 120s


def test_aggregate(tmp_path):
    db = str(tmp_path / "t.db")
    _seed(db)
    apps, total = report.aggregate_by_app("2026-10-20", "2026-10-20", db)
    assert total == 660.0
    by_name = {a["app_name"]: a for a in apps}
    assert by_name["Code.exe"]["seconds"] == 480.0
    assert by_name["Code.exe"]["percent"] == pytest.approx(72.7, abs=0.1)
    assert by_name["Chrome.exe"]["seconds"] == 180.0


def test_summary(tmp_path):
    db = str(tmp_path / "t.db")
    _seed(db)
    s = report.summary("2026-10-20", "2026-10-20", db)
    assert s["app_count"] == 2
    assert s["top_app"] == "Code.exe"
    assert s["total_seconds"] == 660.0


def test_timeline_day(tmp_path):
    db = str(tmp_path / "t.db")
    _seed(db)
    t = report.timeline("2026-10-19", "2026-10-20", bucket="day", db_path=db)
    assert t["labels"] == ["Oct 19", "Oct 20"]
    assert t["seconds"][0] == 0.0
    assert t["seconds"][1] == 660.0


def test_export(tmp_path):
    db = str(tmp_path / "t.db")
    _seed(db)
    csv_text = report.export_csv("2026-10-20", "2026-10-20", db)
    assert "Code.exe" in csv_text
    js = report.export_json("2026-10-20", "2026-10-20", db)
    assert '"app_name": "Code.exe"' in js


def test_daily_breakdown(tmp_path):
    db = str(tmp_path / "t.db")
    storage.init_db(db)
    s = storage.start_session("Code.exe", "a", started_at=1000.0, date="2026-10-19", db_path=db)
    storage.end_session(s, ended_at=1360.0, db_path=db)  # 360s on 10-19
    s = storage.start_session("Code.exe", "c", started_at=1000.0, date="2026-10-20", db_path=db)
    storage.end_session(s, ended_at=1120.0, db_path=db)  # 120s on 10-20
    s = storage.start_session("Chrome.exe", "b", started_at=1000.0, date="2026-10-20", db_path=db)
    storage.end_session(s, ended_at=1180.0, db_path=db)  # 180s on 10-20

    days = report.daily_breakdown("2026-10-19", "2026-10-20", db)
    assert [d["date"] for d in days] == ["2026-10-19", "2026-10-20"]
    assert days[0]["total_seconds"] == 360.0
    assert days[0]["apps"][0]["app_name"] == "Code.exe"
    assert days[1]["total_seconds"] == 300.0
    assert {a["app_name"] for a in days[1]["apps"]} == {"Code.exe", "Chrome.exe"}
