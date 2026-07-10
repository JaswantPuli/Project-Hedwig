"""Application-wide constants for Project Hedwig.

Centralises every value that was previously a literal scattered through the
original ``main.py``: file-system paths, Google Drive scopes, and the timing /
sizing "magic numbers" that govern watching, retries and UI rendering.

Keeping these in one place makes the behaviour of the application auditable and
tunable without hunting through the code.  The numeric values here are the exact
values used by the original single-file implementation, so behaviour is
unchanged.
"""

from __future__ import annotations

import os
import sys

APP_VERSION: str = "0.1.0"

# ---------------------------------------------------------------------------
# Application root and data-file locations
# ---------------------------------------------------------------------------
# When frozen by PyInstaller (see ``main.spec``) the data files live next to the
# executable; otherwise they live next to the source files.  This mirrors the
# original ``getattr(sys, "frozen", False)`` handling exactly.
if getattr(sys, "frozen", False):
    ROOT: str = os.path.dirname(sys.executable)
else:
    ROOT = os.path.dirname(os.path.abspath(__file__))

CONFIG_PATH: str = os.path.join(ROOT, "config.json")
LOGS_PATH: str = os.path.join(ROOT, "logs.json")
FAILED_PATH: str = os.path.join(ROOT, "failed.json")

# OAuth token / client-secret files (authentication is OAuth, unchanged).
TOKEN_PATH: str = os.path.join(ROOT, "token.json")
CREDENTIALS_PATH: str = os.path.join(ROOT, "credentials.json")

# ---------------------------------------------------------------------------
# Google Drive
# ---------------------------------------------------------------------------
SCOPES: list[str] = ["https://www.googleapis.com/auth/drive"]

# Root of the fixed Drive folder hierarchy that every upload is nested under:
#   DRIVE_ROOT_FOLDER_NAME / course / grade / batch_code / Month Year / subject / Date
DRIVE_ROOT_FOLDER_NAME: str = "Kothapet"

# strftime patterns for the month and date folder levels of that hierarchy.
MONTH_YEAR_FORMAT: str = "%B %Y"
DATE_FOLDER_FORMAT: str = "%Y-%m-%d"

# ---------------------------------------------------------------------------
# Watcher / file-stability tuning
# ---------------------------------------------------------------------------
# Maximum time to wait for a freshly-created file to become readable (i.e. the
# teacher's export has finished writing) before giving up on it.
FILE_STABILITY_TIMEOUT_SECONDS: int = 600

# Poll interval used while waiting for a file to become stable.
FILE_STABILITY_POLL_SECONDS: float = 2.0

# watchdog can emit several events for a single file creation; a second event for
# the same path within this window is treated as a duplicate and ignored.
DUPLICATE_EVENT_WINDOW_SECONDS: float = 15.0

# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------
WINDOW_GEOMETRY: str = "800x550"
OVERLAY_GEOMETRY: str = "420x360"

# Fixed pixel height of the scrollable batch-codes editor in the Config tab.
BATCH_CODES_CANVAS_HEIGHT: int = 220

# Grades are a fixed pair in the overlay's default option list.
GRADE_OPTIONS: list[str] = ["11", "12"]

# Number of most-recent log entries rendered in the Logs tab.
MAX_LOG_LINES: int = 200

# ---------------------------------------------------------------------------
# Sounds (Windows winsound)
# ---------------------------------------------------------------------------
# Duration the app beeps to demand attention after an upload/auth failure.
ERROR_BEEP_SECONDS: float = 5.0

# Duration of the softer "upload error" attention tone played from upload_process.
UPLOAD_ERROR_TONE_SECONDS: float = 3.0
