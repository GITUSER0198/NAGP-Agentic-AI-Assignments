"""Booking data: a read-only seed file plus a runtime state file.

data/bookings.json is tracked in git and never written at runtime. Approved changes go to
data/bookings.state.json (git-ignored). Deleting the state file resets the demo.
"""

from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path
from typing import Any

from concierge import config

_lock = threading.Lock()


class BookingStore:
    def __init__(self, seed_file: Path | None = None, state_file: Path | None = None):
        self.seed_file = seed_file or config.path_setting("seed_file")
        self.state_file = state_file or config.path_setting("state_file")

    def _read(self) -> dict[str, Any]:
        source = self.state_file if self.state_file.exists() else self.seed_file
        with open(source, encoding="utf-8") as fh:
            return json.load(fh)

    def _write(self, data: dict[str, Any]) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp, self.state_file)

    def snapshot(self) -> dict[str, Any]:
        with _lock:
            return copy.deepcopy(self._read())

    def hostel(self) -> dict[str, Any]:
        return self.snapshot()["hostel"]

    def checklists(self) -> dict[str, list[dict[str, str]]]:
        return self.snapshot()["checklists"]

    def guests(self) -> list[dict[str, Any]]:
        return self.snapshot()["guests"]

    def find_guest(self, guest_id: str) -> dict[str, Any] | None:
        return next((g for g in self.guests() if g["guest_id"] == guest_id), None)

    def update_guest(self, guest_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        with _lock:
            data = self._read()
            for guest in data["guests"]:
                if guest["guest_id"] == guest_id:
                    guest.update(changes)
                    self._write(data)
                    return copy.deepcopy(guest)
        raise KeyError(guest_id)

    def reset(self) -> bool:
        """Drop runtime changes. Returns True if there was anything to drop."""
        with _lock:
            if self.state_file.exists():
                self.state_file.unlink()
                return True
            return False
