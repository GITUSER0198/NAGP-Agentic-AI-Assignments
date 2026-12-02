"""File logging for the detached processes (they have no console)."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from concierge import config


def setup(name: str) -> None:
    log_dir = config.path_setting("log_dir")
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(log_dir / f"{name}.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stdout is None or sys.stderr is None:
        # No console when started in the background: redirect stdout and stderr to the log file.
        stream = open(log_dir / f"{name}.out.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or stream
        sys.stderr = sys.stderr or stream
    else:
        console = logging.StreamHandler()
        console.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        root.addHandler(console)
