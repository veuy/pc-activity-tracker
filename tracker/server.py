"""Local web dashboard server (stdlib only)."""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import autostart, config, report, state

log = logging.getLogger(__name__)

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


def _range_bounds(rng: str, query: dict):
    today = date.today()
    if rng == "7d":
        return (today - timedelta(days=6)).isoformat(), today.isoformat()
    if rng == "30d":
        return (today - timedelta(days=29)).isoformat(), today.isoformat()
    if rng == "custom":
        start = (query.get("start") or [None])[0]
        end = (query.get("end") or [None])[0]
        return start, end
    return today.isoformat(), today.isoformat()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the console quiet
        pass

    def do_GET(self):
        log.debug("GET %s", self.path)
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path.startswith("/api/"):
            self._handle_api(path, query)
        else:
            self._serve_static(path)

    def do_POST(self):
        log.debug("POST %s", self.path)
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/settings":
            self._handle_settings_post()
        else:
            self._send_json({"error": "not found"}, status=404)

    def _handle_settings_post(self) -> None:
        try:
            data = json.loads(self._read_body() or "{}")
        except json.JSONDecodeError:
            self._send_json({"error": "invalid JSON"}, status=400)
            return
        enabled = bool(data.get("autostart", False))
        if enabled:
            if not autostart.enable():
                log.warning("autostart enable failed (not frozen)")
                self._send_json({"error": "autostart unavailable (not packaged)"}, status=400)
                return
        else:
            autostart.disable()
        log.info("autostart set to %s", enabled)
        self._send_json({"autostart": autostart.is_enabled()})

    def _read_body(self) -> str:
        length = int(self.headers.get("Content-Length", 0) or 0)
        if length <= 0:
            return ""
        return self.rfile.read(length).decode("utf-8")

    def _handle_api(self, path: str, query: dict) -> None:
        rng = (query.get("range") or ["today"])[0]
        start, end = _range_bounds(rng, query)

        if path == "/api/summary":
            self._send_json(report.summary(start, end))
        elif path == "/api/timeline":
            bucket = "hour" if rng == "today" else "day"
            self._send_json(report.timeline(start, end, bucket=bucket))
        elif path == "/api/apps":
            apps, _ = report.aggregate_by_app(start, end)
            self._send_json({"apps": apps})
        elif path == "/api/status":
            self._send_json(
                {
                    "tracking": state.state.tracking,
                    "paused": state.state.paused,
                }
            )
        elif path == "/api/settings":
            self._send_json(
                {
                    "autostart": autostart.is_enabled(),
                    "available": autostart.is_frozen(),
                }
            )
        elif path == "/api/days":
            self._send_json({"days": report.daily_breakdown(start, end)})
        elif path == "/api/export":
            fmt = (query.get("format") or ["json"])[0]
            self._export(fmt, start, end)
        else:
            self._send_json({"error": "not found"}, status=404)

    def _export(self, fmt: str, start, end) -> None:
        if fmt == "csv":
            content = report.export_csv(start, end)
            ctype = "text/csv; charset=utf-8"
            filename = "activity.csv"
        else:
            content = report.export_json(start, end)
            ctype = "application/json; charset=utf-8"
            filename = "activity.json"
        payload = content.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _serve_static(self, path: str) -> None:
        rel = path.lstrip("/")
        if rel in ("", "/"):
            rel = "index.html"
        base = config.dashboard_dir().resolve()
        target = (base / rel).resolve()
        if not str(target).startswith(str(base)) or not target.is_file():
            self.send_error(404)
            return
        payload = target.read_bytes()
        ctype = _CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, data: dict, status: int = 200) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def make_server(settings: dict) -> ThreadingHTTPServer:
    log.info("dashboard server listening on %s:%s", settings["host"], settings["port"])
    return ThreadingHTTPServer((settings["host"], settings["port"]), Handler)
