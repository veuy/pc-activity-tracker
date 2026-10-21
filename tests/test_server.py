import json
import threading
import urllib.request
from pathlib import Path

from tracker import config, server, storage


def test_api_endpoints(tmp_path, monkeypatch):
    db = str(tmp_path / "t.db")
    monkeypatch.setattr(config, "db_path", lambda: Path(db))

    storage.init_db()
    s = storage.start_session("Code.exe", "main.py", started_at=1000.0, date="2026-10-20")
    storage.end_session(s, ended_at=1360.0)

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

        with urllib.request.urlopen(f"{base}/") as r:
            assert b"Activity" in r.read()
    finally:
        httpd.shutdown()
        httpd.server_close()
