from datetime import datetime

import pytest

from tracker import report, storage


def _ts(*args):
    """Local-time epoch for the given (year, month, day, hour, minute)."""
    return datetime(*args).timestamp()


def _seed(db):
    storage.init_db(db)
    s = storage.start_session("Code.exe", "a", started_at=_ts(2026, 10, 20, 9, 0), db_path=db)
    storage.end_session(s, ended_at=_ts(2026, 10, 20, 9, 6), db_path=db)  # 360s
    s = storage.start_session("Chrome.exe", "b", started_at=_ts(2026, 10, 20, 10, 0), db_path=db)
    storage.end_session(s, ended_at=_ts(2026, 10, 20, 10, 3), db_path=db)  # 180s
    s = storage.start_session("Code.exe", "c", started_at=_ts(2026, 10, 20, 11, 0), db_path=db)
    storage.end_session(s, ended_at=_ts(2026, 10, 20, 11, 2), db_path=db)  # 120s


def test_aggregate(tmp_path):
    db = str(tmp_path / "t.db")
    _seed(db)
    apps, total = report.aggregate_by_app("2026-10-20", "2026-10-20", "foreground", db)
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
    assert s["audio_seconds"] == 0.0
    assert s["audio_apps"] == []


def test_timeline_day(tmp_path):
    db = str(tmp_path / "t.db")
    _seed(db)
    t = report.timeline("2026-10-19", "2026-10-20", bucket="day", db_path=db)
    assert t["labels"] == ["Oct 19", "Oct 20"]
    assert t["seconds"][0] == 0.0
    assert t["seconds"][1] == 660.0


def test_timeline_hour_splits_across_buckets(tmp_path):
    db = str(tmp_path / "t.db")
    storage.init_db(db)
    s = storage.start_session("Code.exe", "a", started_at=_ts(2026, 10, 20, 9, 30), db_path=db)
    storage.end_session(s, ended_at=_ts(2026, 10, 20, 11, 30), db_path=db)  # 2h across 3 hours

    t = report.timeline("2026-10-20", "2026-10-20", bucket="hour", db_path=db)
    assert t["labels"] == [f"{h:02d}:00" for h in range(24)]
    assert t["seconds"][9] == pytest.approx(1800.0)
    assert t["seconds"][10] == pytest.approx(3600.0)
    assert t["seconds"][11] == pytest.approx(1800.0)


def test_timeline_day_splits_midnight(tmp_path):
    db = str(tmp_path / "t.db")
    storage.init_db(db)
    s = storage.start_session("Code.exe", "a", started_at=_ts(2026, 10, 20, 23, 0), db_path=db)
    storage.end_session(s, ended_at=_ts(2026, 10, 21, 2, 0), db_path=db)  # 3h across midnight

    t = report.timeline("2026-10-20", "2026-10-21", bucket="day", db_path=db)
    assert t["labels"] == ["Oct 20", "Oct 21"]
    assert t["seconds"][0] == pytest.approx(3600.0)
    assert t["seconds"][1] == pytest.approx(7200.0)


def test_daily_breakdown_splits_midnight(tmp_path):
    db = str(tmp_path / "t.db")
    storage.init_db(db)
    s = storage.start_session("Code.exe", "a", started_at=_ts(2026, 10, 20, 23, 0), db_path=db)
    storage.end_session(s, ended_at=_ts(2026, 10, 21, 2, 0), db_path=db)  # 3h

    days = report.daily_breakdown("2026-10-20", "2026-10-21", db)
    assert [d["date"] for d in days] == ["2026-10-20", "2026-10-21"]
    assert days[0]["total_seconds"] == pytest.approx(3600.0)
    assert days[1]["total_seconds"] == pytest.approx(7200.0)


def test_audio_excluded_from_foreground_totals(tmp_path):
    db = str(tmp_path / "t.db")
    storage.init_db(db)
    s = storage.start_session("Code.exe", "a", started_at=_ts(2026, 10, 20, 9, 0), kind="foreground", db_path=db)
    storage.end_session(s, ended_at=_ts(2026, 10, 20, 10, 0), db_path=db)  # 1h
    s = storage.start_session("Spotify.exe", "", started_at=_ts(2026, 10, 20, 9, 0), kind="audio", db_path=db)
    storage.end_session(s, ended_at=_ts(2026, 10, 20, 10, 0), db_path=db)  # 1h overlapping

    summ = report.summary("2026-10-20", "2026-10-20", db)
    assert summ["total_seconds"] == 3600.0
    assert summ["audio_seconds"] == 3600.0
    assert summ["app_count"] == 1
    assert summ["top_app"] == "Code.exe"

    audio, atotal = report.aggregate_by_app("2026-10-20", "2026-10-20", "audio", db)
    assert atotal == 3600.0
    assert audio[0]["app_name"] == "Spotify.exe"


def test_export_includes_kind(tmp_path):
    db = str(tmp_path / "t.db")
    storage.init_db(db)
    s = storage.start_session("Spotify.exe", "", started_at=_ts(2026, 10, 20, 9, 0), kind="audio", db_path=db)
    storage.end_session(s, ended_at=_ts(2026, 10, 20, 9, 6), db_path=db)
    csv_text = report.export_csv("2026-10-20", "2026-10-20", db)
    assert "Spotify.exe" in csv_text
    assert "kind" in csv_text.splitlines()[0]
    js = report.export_json("2026-10-20", "2026-10-20", db)
    assert '"kind": "audio"' in js
