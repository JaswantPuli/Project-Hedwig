"""Configuration loading, persistence and defaults for Project Hedwig.

The on-disk format of ``config.json`` is unchanged from the original
single-file application, so existing configuration files keep working.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Optional

from constants import CONFIG_PATH

# The default configuration written the first time the app runs on a machine.
# Kept byte-for-byte compatible with the original DEFAULT_CONFIG so a fresh
# install behaves identically.
DEFAULT_CONFIG: dict[str, Any] = {
    "watch_folder": "destination",
    "batch_codes": {
        "AJ1": "AJ1_CODE",
        "AJ2": "AJ2_CODE",
        "AJ3": "AJ3_CODE",
        "AJ4": "AJ4_CODE",
        "AJ5": "AJ5_CODE",
        "LJ1": "LJ1_CODE",
        "LJ2": "LJ2_CODE",
        "LJ3": "LJ3_CODE",
        "LJ4": "LJ4_CODE",
        "LJ5": "LJ5_CODE",
        "AN1": "AN1_CODE",
        "AN2": "AN2_CODE",
        "AN3": "AN3_CODE",
        "AN4": "AN4_CODE",
        "AN5": "AN5_CODE",
        "LN1": "LN1_CODE",
        "LN2": "LN2_CODE",
        "LN3": "LN3_CODE",
        "LN4": "LN4_CODE",
        "LN5": "LN5_CODE",
    },
    "subjects": [
        "Maths",
        "Physics",
        "Chemistry",
        "English",
        "Sanskrit",
        "Botany",
        "Zoology",
        "Biology",
    ],
    "courses": [
        "JEE",
        "NEET",
    ],
    "course_rules": {
        "JEE": {
            "11": {
                "batches": ["AJ1", "AJ2", "AJ3", "AJ4", "AJ5"],
                "subjects": ["Maths", "Physics", "Chemistry"],
            },
            "12": {
                "batches": ["LJ1", "LJ2", "LJ3", "LJ4", "LJ5"],
                "subjects": ["Maths", "Physics", "Chemistry"],
            },
        },
        "NEET": {
            "11": {
                "batches": ["AN1", "AN2", "AN3", "AN4", "AN5"],
                "subjects": ["Physics", "Chemistry", "Botany", "Zoology", "Biology"],
            },
            "12": {
                "batches": ["LN1", "LN2", "LN3", "LN4", "LN5"],
                "subjects": ["Physics", "Chemistry", "Botany", "Zoology", "Biology"],
            },
        },
    },
    "drive_root_folder_id": "1ZApXDSBb9maMw4Ik1etpgrDInZNdG-LB",
    "last_selection": {
        "course": "NEET",
        "grade": "12",
        "batch": "LN3",
        "subject": "Biology",
    },
}

# Callback signature used to emit a log entry when the config is saved.
LogCallback = Callable[[str, dict[str, Any]], None]


class ConfigManager:
    """Owns the in-memory configuration and its ``config.json`` persistence.

    The manager deliberately knows nothing about logging directly; the App wires
    an ``on_saved`` callback so that every save still emits the ``CONFIG_SAVED``
    log entry exactly as the original implementation did, without coupling this
    module to the logger.
    """

    def __init__(self, config_path: str = CONFIG_PATH) -> None:
        self.config_path = config_path
        self.data: dict[str, Any] = {}
        self.on_saved: Optional[LogCallback] = None

    def load(self) -> dict[str, Any]:
        """Read the configuration from disk into memory and return it."""
        with open(self.config_path, "r", encoding="utf-8") as handle:
            self.data = json.load(handle)
        return self.data

    def save(self, new_config: Optional[dict[str, Any]] = None) -> None:
        """Persist the configuration, optionally replacing it first.

        Passing ``new_config`` swaps the in-memory configuration before writing,
        matching the original ``save_config(new_conf)`` contract.  After writing
        the ``on_saved`` callback (if set) records a ``CONFIG_SAVED`` entry.
        """
        if new_config is not None:
            self.data = new_config
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, indent=2)
        if self.on_saved is not None:
            self.on_saved("CONFIG_SAVED", {"config": self.data})

    # Convenience proxies so callers can treat the manager like the old dict.
    def get(self, key: str, default: Any = None) -> Any:
        """Return ``self.data[key]`` or ``default`` (dict-style access)."""
        return self.data.get(key, default)

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.data[key] = value
