"""Logging configuration for the tracker.

Logs go to a rotating file in the app data directory and, when available, to
the console (stderr). Call :func:`setup_logging` once at startup.
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from . import config

_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(level: int = logging.INFO) -> None:
    """Configure root logging (idempotent: safe to call more than once)."""
    root = logging.getLogger()
    if root.handlers:
        return
    root.setLevel(level)

    formatter = logging.Formatter(_FORMAT, _DATE_FORMAT)

    try:
        fh = RotatingFileHandler(
            config.data_dir() / "tracker.log",
            maxBytes=1_000_000,  # 1 MB
            backupCount=3,
            encoding="utf-8",
        )
        fh.setFormatter(formatter)
        root.addHandler(fh)
    except OSError:
        # Fall back to console-only logging if the file can't be opened.
        pass

    if sys.stderr is not None:  # absent in a windowed (frozen) build
        sh = logging.StreamHandler()
        sh.setFormatter(formatter)
        root.addHandler(sh)
