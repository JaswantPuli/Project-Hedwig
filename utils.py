"""Small, dependency-free helpers shared across Project Hedwig modules."""

from __future__ import annotations

import json
import os
from typing import Any


def ensure_file(file_path: str, default: Any) -> None:
    """Create ``file_path`` with a JSON-serialised ``default`` if it is missing.

    Used at start-up to guarantee ``config.json``, ``logs.json`` and
    ``failed.json`` exist before anything tries to read them.  Existing files are
    never overwritten, preserving the user's data across restarts.
    """
    if not os.path.exists(file_path):
        with open(file_path, "w", encoding="utf-8") as handle:
            json.dump(default, handle, indent=2)


def resolve_path(path_value: str, root: str) -> str:
    """Return ``path_value`` as an absolute path, anchoring relatives to ``root``.

    Mirrors the original behaviour used when resolving the (optional) service
    account key file: absolute paths are returned untouched, relative ones are
    joined onto the application root.
    """
    if os.path.isabs(path_value):
        return path_value
    return os.path.join(root, path_value)
