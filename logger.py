"""Structured, file-backed logging for Project Hedwig.

Every log entry keeps the original schema -- ``{"time", "level", "payload"}``
with an ISO-8601 UTC timestamp -- so existing ``logs.json`` files load and
render unchanged.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Callable, Optional

# ``UTC`` was imported from ``datetime`` in the original code (Python 3.11+).
# Import it the same way to keep timestamps byte-identical.
from datetime import UTC

from constants import LOGS_PATH


class Logger:
    """Appends log entries to ``logs.json`` and notifies the UI on change.

    The in-memory ``entries`` list is the single source of truth that both the
    file and the Logs tab are rendered from, exactly as before.  An optional
    ``on_change`` callback lets the UI refresh itself whenever a new entry is
    written, replacing the original ``hasattr(self, 'logs_text')`` check.
    """

    def __init__(self, logs_path: str = LOGS_PATH) -> None:
        self.logs_path = logs_path
        self.entries: list[dict[str, Any]] = []
        self.on_change: Optional[Callable[[], None]] = None

    def load(self) -> list[dict[str, Any]]:
        """Load existing entries from disk, tolerating a corrupt/empty file."""
        with open(self.logs_path, "r", encoding="utf-8") as handle:
            try:
                self.entries = json.load(handle)
            except Exception:
                # A truncated or malformed log file must not stop the app from
                # starting; fall back to an empty history as the original did.
                self.entries = []
        return self.entries

    def log(self, level: str, payload: dict[str, Any]) -> None:
        """Record one entry, persist the full log, and refresh the UI."""
        entry = {
            "time": datetime.now(UTC).isoformat(),
            "level": level,
            "payload": payload,
        }
        self.entries.append(entry)
        with open(self.logs_path, "w", encoding="utf-8") as handle:
            json.dump(self.entries, handle, indent=2)
        if self.on_change is not None:
            self.on_change()
