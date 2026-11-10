"""Local web dashboard server (stdlib only)."""
from __future__ import annotations

import json
import logging
import secrets
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import autostart, config, report, state

log = logging.getLogger(__name__)

# Hostnames the dashboard may legitimately be served from. Requests addressed
# to any other host are rejected to prevent DNS-rebinding attacks.
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _hostname_from(host_header: str) -> str:
    """Extract the bare hostname from a Host/Origin value (drop port and brackets)."""
    if not host_header:
        return ""
    return host_header.rsplit(":", 1)[0].strip("[]")

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


def _valid_date(value: str) -> bool:
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except (ValueError, TypeError):
        return False


def _range_bounds(rng: str, query: dict):
    today = date.today()
    if rng == "7d":
        return (today - timedelta(days=6)).isoformat(), today.isoformat()
    if rng == "30d":
        return (today - timedelta(days=29)).isoformat(), today.isoformat()
    if rng == "custom":
        start = (query.get("start") or [None])[0]
        end = (query.get("end") or [None])[0]
        for value in (start, end):
            if value is not None and not _valid_date(value):
                raise ValueError(f"invalid date: {value!r}")
        return start, end
    return today.isoformat(), today.isoformat()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the console quiet
        pass

    def _authorized(self, query: dict) -> bool:
        """Require the per-launch token and a loopback Host header."""
        token = getattr(self.server, "token", None)
        provided = (query.get("token") or [None])[0]
        if token is not None and (provided is None or not secrets.compare_digest(provided, token)):
            log.warning("rejected request with missing/invalid token")
            return False
        hostname = _hostname_from(self.headers.get("Host", ""))
        allowed = getattr(self.server, "allowed_hosts", _LOOPBACK_HOSTS)
        if hostname and hostname not in allowed:
            log.warning("rejected request for unexpected host: %s", hostname)
            return False
        return True

    def _origin_ok(self) -> bool:
        """Reject cross-site Origin headers (state-changing requests only)."""
        origin = self.headers.get("Origin", "")
        if not origin:
            return True  # no Origin header (e.g. CLI); the token already gates access
        hostname = _hostname_from(origin.partition("://")[2])
        allowed = getattr(self.server, "allowed_hosts", _LOOPBACK_HOSTS)
        if hostname not in allowed:
            log.warning("rejected request with unexpected origin: %s", origin)
            return False
        return True

    def do_GET(self):
        log.debug("GET %s", self.path)
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path.startswith("/api/"):
            if not self._authorized(query):
                self._send_json({"error": "forbidden"}, status=403)
                return
            self._handle_api(path, query)
        else:
            self._serve_static(path)

    def do_POST(self):
        log.debug("POST %s", self.path)
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if not self._authorized(query) or not self._origin_ok():
            self._send_json({"error": "forbidden"}, status=403)
            return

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
        try:
            start, end = _range_bounds(rng, query)
        except ValueError:
            self._send_json({"error": "invalid date range"}, status=400)
            return

        if path == "/api/summary":
            self._send_json(report.summary(start, end))
        elif path == "/api/timeline":
            bucket = "hour" if rng == "today" else "day"
            self._send_json(report.timeline(start, end, bucket=bucket))
        elif path == "/api/apps":
            apps, _ = report.aggregate_by_app(start, end, kind="foreground")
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
        self.send_header("Cache-Control", "no-store")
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
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def _send_json(self, data: dict, status: int = 200) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)


class _TrackerServer(ThreadingHTTPServer):
    """HTTPServer that also carries the per-launch token and allowed hosts."""

    token: str | None
    allowed_hosts: set[str]


def make_server(settings: dict, token: str | None = None) -> ThreadingHTTPServer:
    httpd = _TrackerServer((settings["host"], settings["port"]), Handler)
    httpd.token = token
    allowed = set(_LOOPBACK_HOSTS)
    allowed.add(settings["host"])
    httpd.allowed_hosts = allowed
    log.info("dashboard server listening on %s:%s", settings["host"], settings["port"])
    return httpd
