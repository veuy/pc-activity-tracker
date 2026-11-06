"""Aggregation and export helpers for activity reports."""
from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import List, Optional

from . import storage


def _fmt_dt(ts: float) -> str:
    return datetime.fromtimestamp(ts).isoformat(timespec="seconds")


def _clip_session(started_at: float, duration: float, bucket: str):
    """Yield ``(bucket_start_dt, seconds)`` clipped to hour/day boundaries."""
    cur = started_at
    end = started_at + duration
    while cur < end:
        dt = datetime.fromtimestamp(cur)
        if bucket == "hour":
            nxt = (dt + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        else:
            nxt = (dt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        nxt_ts = datetime.timestamp(nxt)
        seg_end = min(end, nxt_ts)
        if cur < seg_end:
            yield dt, seg_end - cur
        cur = nxt_ts


def aggregate_by_app(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    kind: Optional[str] = None,
    db_path: Optional[str] = None,
):
    sessions = storage.get_sessions(start_date, end_date, db_path)
    totals: dict = defaultdict(float)
    for s in sessions:
        if kind is not None and s["kind"] != kind:
            continue
        d = s["duration_seconds"] or 0
        if d > 0:
            totals[s["app_name"]] += d
    grand = sum(totals.values()) or 1.0
    items = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    apps = [
        {
            "app_name": name,
            "seconds": round(secs, 1),
            "percent": round(secs / grand * 100.0, 1),
        }
        for name, secs in items
    ]
    return apps, round(sum(totals.values()), 1)


def summary(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db_path: Optional[str] = None,
) -> dict:
    fg_apps, fg_total = aggregate_by_app(start_date, end_date, "foreground", db_path)
    audio_apps, audio_total = aggregate_by_app(start_date, end_date, "audio", db_path)
    return {
        "total_seconds": fg_total,
        "audio_seconds": audio_total,
        "app_count": len(fg_apps),
        "top_app": fg_apps[0]["app_name"] if fg_apps else None,
        "apps": fg_apps,
        "audio_apps": audio_apps,
    }


def daily_breakdown(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db_path: Optional[str] = None,
) -> list:
    """Per-day totals and app breakdown, sorted by date ascending."""
    sessions = storage.get_sessions(start_date, end_date, db_path)
    days: dict = {}
    for s in sessions:
        if s["kind"] != "foreground":
            continue
        d = s["duration_seconds"] or 0
        if d <= 0:
            continue
        for dt, secs in _clip_session(s["started_at"], d, "day"):
            day = days.setdefault(dt.strftime("%Y-%m-%d"), {"total": 0.0, "apps": defaultdict(float)})
            day["total"] += secs
            day["apps"][s["app_name"]] += secs

    result = []
    for date_str in sorted(days):
        day = days[date_str]
        grand = day["total"] or 1.0
        apps = [
            {
                "app_name": name,
                "seconds": round(secs, 1),
                "percent": round(secs / grand * 100.0, 1),
            }
            for name, secs in sorted(day["apps"].items(), key=lambda kv: kv[1], reverse=True)
        ]
        result.append(
            {"date": date_str, "total_seconds": round(day["total"], 1), "apps": apps}
        )
    return result


def timeline(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    bucket: str = "day",
    db_path: Optional[str] = None,
) -> dict:
    """Return ``{"labels": [...], "seconds": [...]}`` for a bar chart."""
    sessions = storage.get_sessions(start_date, end_date, db_path)
    buckets: dict = defaultdict(float)
    for s in sessions:
        if s["kind"] != "foreground":
            continue
        d = s["duration_seconds"] or 0
        if d <= 0:
            continue
        for dt, secs in _clip_session(s["started_at"], d, bucket):
            key = dt.strftime("%Y-%m-%d %H") if bucket == "hour" else dt.strftime("%Y-%m-%d")
            buckets[key] += secs

    s_date = datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else date.today()
    e_date = datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else date.today()
    labels: List[str] = []
    seconds: List[float] = []

    cur = s_date
    while cur <= e_date:
        if bucket == "hour":
            for h in range(24):
                key = cur.strftime("%Y-%m-%d") + f" {h:02d}"
                labels.append(f"{h:02d}:00")
                seconds.append(round(buckets.get(key, 0.0), 1))
        else:
            key = cur.strftime("%Y-%m-%d")
            labels.append(cur.strftime("%b %d"))
            seconds.append(round(buckets.get(key, 0.0), 1))
        cur += timedelta(days=1)

    return {"labels": labels, "seconds": seconds}


def export_csv(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db_path: Optional[str] = None,
) -> str:
    sessions = storage.get_sessions(start_date, end_date, db_path)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["date", "app_name", "window_title", "kind", "started_at", "ended_at", "duration_seconds"]
    )
    for s in sessions:
        writer.writerow(
            [
                s["date"],
                s["app_name"],
                s["window_title"],
                s["kind"],
                _fmt_dt(s["started_at"]),
                _fmt_dt(s["ended_at"]) if s["ended_at"] else "",
                s["duration_seconds"],
            ]
        )
    return buf.getvalue()


def export_json(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db_path: Optional[str] = None,
) -> str:
    sessions = storage.get_sessions(start_date, end_date, db_path)
    data = []
    for s in sessions:
        data.append(
            {
                "date": s["date"],
                "app_name": s["app_name"],
                "window_title": s["window_title"],
                "kind": s["kind"],
                "started_at": _fmt_dt(s["started_at"]),
                "ended_at": _fmt_dt(s["ended_at"]) if s["ended_at"] else None,
                "duration_seconds": s["duration_seconds"],
            }
        )
    return json.dumps(data, indent=2)
