import json
import socket
import threading
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from tracker import config, server, storage


def test_api_endpoints(tmp_path, monkeypatch):
    db = str(tmp_path / "t.db")
    monkeypatch.setattr(config, "db_path", lambda: Path(db))

    storage.init_db()
    s = storage.start_session("Code.exe", "main.py", started_at=datetime(2026, 10, 20, 9, 0).timestamp())
    storage.end_session(s, ended_at=datetime(2026, 10, 20, 9, 6).timestamp())

    httpd = server.make_server({"host": "127.0.0.1", "port": 0})
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    base = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(
            f"{base}/api/summary?range=custom&start=2026-10-20&end=2026-10-20"
        ) as r:
            data = json.loads(r.read())
        assert data["total_seconds"] == 360.0
        assert data["top_app"] == "Code.exe"

        with urllib.request.urlopen(f"{base}/api/status") as r:
            assert "tracking" in json.loads(r.read())

        with urllib.request.urlopen(
            f"{base}/api/days?range=custom&start=2026-10-20&end=2026-10-20"
        ) as r:
            days = json.loads(r.read())["days"]
        assert len(days) == 1
        assert days[0]["date"] == "2026-10-20"
        assert days[0]["total_seconds"] == 360.0

        with urllib.request.urlopen(f"{base}/") as r:
            assert b"Activity" in r.read()
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_settings_api():
    httpd = server.make_server({"host": "127.0.0.1", "port": 0})
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    base = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(f"{base}/api/settings") as r:
            data = json.loads(r.read())
        assert data["autostart"] is False
        assert data["available"] is False

        req = urllib.request.Request(
            f"{base}/api/settings",
            data=json.dumps({"autostart": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req)
            raise AssertionError("expected 400 when not frozen")
        except urllib.error.HTTPError as e:
            assert e.code == 400
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_api_auth():
    httpd = server.make_server({"host": "127.0.0.1", "port": 0}, token="s3cret")
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    base = f"http://127.0.0.1:{port}"
    try:
        # Missing token -> 403
        try:
            urllib.request.urlopen(f"{base}/api/status")
            raise AssertionError("expected 403 without token")
        except urllib.error.HTTPError as e:
            assert e.code == 403

        # Wrong host (DNS rebinding) -> 403 even with the right token
        with socket.create_connection(("127.0.0.1", port)) as s:
            s.sendall(
                "GET /api/status?token=s3cret HTTP/1.1\r\n"
                "Host: evil.example.com\r\nConnection: close\r\n\r\n".encode()
            )
            status_line = s.recv(4096).split(b"\r\n", 1)[0]
        assert b"403" in status_line

        # Cross-site Origin on POST -> 403
        req = urllib.request.Request(
            f"{base}/api/settings?token=s3cret",
            data=json.dumps({"autostart": True}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Origin": "http://evil.example.com"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req)
            raise AssertionError("expected 403 for cross-site origin")
        except urllib.error.HTTPError as e:
            assert e.code == 403

        # Correct token -> 200
        with urllib.request.urlopen(f"{base}/api/status?token=s3cret") as r:
            assert "tracking" in json.loads(r.read())
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_invalid_date_returns_400():
    httpd = server.make_server({"host": "127.0.0.1", "port": 0})
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    base = f"http://127.0.0.1:{port}"
    try:
        try:
            urllib.request.urlopen(
                f"{base}/api/summary?range=custom&start=not-a-date&end=2026-10-20"
            )
            raise AssertionError("expected 400 for invalid date")
        except urllib.error.HTTPError as e:
            assert e.code == 400
    finally:
        httpd.shutdown()
        httpd.server_close()
