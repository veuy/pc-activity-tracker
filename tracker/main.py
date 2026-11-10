"""Entry point: tray icon, watcher loop, and dashboard server."""
from __future__ import annotations

import argparse
import logging
import secrets
import threading
from datetime import date, timedelta

from . import (
    autostart,
    config,
    icon,
    logging_setup,
    report,
    server,
    single_instance,
    state,
    storage,
    watcher,
)

log = logging.getLogger(__name__)


def _format_seconds(secs: float) -> str:
    secs = int(round(secs))
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"


def _dashboard_url(settings: dict, token: str | None = None) -> str:
    url = f"http://{settings['host']}:{settings['port']}/"
    if token:
        url += f"?token={token}"
    return url


def _shutdown(w: watcher.Watcher, httpd, tray_icon=None) -> None:
    log.info("shutting down")
    w.stop()
    w.join(timeout=3)
    if tray_icon is not None:
        try:
            tray_icon.stop()
        except Exception:
            pass
    httpd.shutdown()
    httpd.server_close()


def _run_full(settings: dict, use_tray: bool) -> None:
    from . import window as window_mod

    log.info("starting full app (tray=%s)", use_tray)
    autostart.repair()

    token = secrets.token_urlsafe(24)

    app_state = state.state
    w = watcher.Watcher(settings, app_state)
    w.start()

    httpd = server.make_server(settings, token)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    dashboard = window_mod.DashboardWindow(_dashboard_url(settings, token), close_to_tray=use_tray)
    dashboard.create(hidden=not settings.get("launch_dashboard_on_start", True))

    tray_icon = None
    if use_tray:
        tray_icon = _create_tray(settings, w, dashboard)
        tray_icon.run_detached()

    # Blocks the main thread until the native window is destroyed (Exit).
    dashboard.start()

    _shutdown(w, httpd, tray_icon)


def _create_tray(settings: dict, w: watcher.Watcher, dashboard):
    import pystray

    def on_open(icon, item):
        dashboard.show()

    def on_pause(icon, item):
        w.toggle_pause()

    def on_toggle_autostart(icon, item):
        if autostart.is_enabled():
            autostart.disable()
        else:
            autostart.enable()
        icon.update_menu()

    def on_exit(icon, item):
        icon.stop()
        dashboard.quit()

    menu = pystray.Menu(
        pystray.MenuItem("Open Dashboard", on_open, default=True),
        pystray.MenuItem("Pause / Resume Tracking", on_pause),
        pystray.MenuItem(
            "Start with Windows",
            on_toggle_autostart,
            checked=lambda item: autostart.is_enabled(),
            enabled=lambda item: autostart.is_frozen(),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Exit", on_exit),
    )
    return pystray.Icon(
        "pc-activity-tracker", icon.make_icon_image(), "PC Activity Tracker", menu
    )


def _print_report(kind: str) -> None:
    today = date.today().isoformat()
    if kind == "week":
        start = (date.today() - timedelta(days=6)).isoformat()
        end = today
    else:
        start = end = today
    summ = report.summary(start, end)
    print(f"Active time : {_format_seconds(summ['total_seconds'])}")
    print(f"Apps used   : {summ['app_count']}")
    print(f"Top app     : {summ['top_app'] or '-'}")
    print()
    print(f"{'App':<40} {'Time':>12} {'%':>6}")
    print("-" * 60)
    for a in summ["apps"]:
        print(f"{a['app_name']:<40} {_format_seconds(a['seconds']):>12} {a['percent']:>5.1f}%")


def _print_export(fmt: str) -> None:
    if fmt == "csv":
        print(report.export_csv(), end="")
    else:
        print(report.export_json())


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="PC Activity Tracker")
    parser.add_argument("--report", choices=["today", "week"], help="print a report and exit")
    parser.add_argument("--export", choices=["csv", "json"], help="export all sessions and exit")
    parser.add_argument("--no-tray", action="store_true", help="run the window without a tray icon (closing quits)")
    parser.add_argument("--serve-only", action="store_true", help="run only the dashboard server")
    args = parser.parse_args(argv)

    logging_setup.setup_logging()
    log.info("starting (argv=%r)", argv)

    # --report/--export are short-lived and may run alongside the live app;
    # every other mode must be a single instance.
    long_running = not (args.report or args.export)
    acquired = single_instance.acquire()
    if long_running and not acquired:
        print("PC Activity Tracker is already running.")
        log.warning("another instance is already running; exiting")
        return

    settings = config.load_settings()
    storage.init_db()
    if acquired:
        storage.recover_open_sessions()
    else:
        log.info("app is running; skipping open-session recovery")

    if args.report:
        log.info("running --report %s", args.report)
        _print_report(args.report)
        return
    if args.export:
        log.info("running --export %s", args.export)
        _print_export(args.export)
        return
    if args.serve_only:
        log.info("running --serve-only")
        token = secrets.token_urlsafe(24)
        httpd = server.make_server(settings, token)
        print(f"Dashboard: {_dashboard_url(settings, token)}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            httpd.server_close()
        return

    _run_full(settings, use_tray=not args.no_tray)


if __name__ == "__main__":
    main()
