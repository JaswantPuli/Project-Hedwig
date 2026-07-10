"""Folder watching and file-stability detection for Project Hedwig.

A newly created file is only handed to the upload pipeline once it is *stable* --
i.e. it can be opened for reading without a ``PermissionError``/``OSError``,
which on Windows indicates the writing application has released its lock.  This
conservative, poll-until-readable strategy (up to
``FILE_STABILITY_TIMEOUT_SECONDS``) is preserved exactly from the original
implementation; it deliberately does more than a single "try to open" check.
"""

from __future__ import annotations

import os
import time
from typing import Callable, Optional

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from constants import (
    FILE_STABILITY_POLL_SECONDS,
    FILE_STABILITY_TIMEOUT_SECONDS,
)

# Callback invoked with the path of a file once it is confirmed stable.
FileReadyCallback = Callable[[str], None]


class NewFileHandler(FileSystemEventHandler):
    """watchdog handler that waits for new files to stabilise before reporting.

    On a file-creation event it blocks (on the observer's thread, as before)
    until the file becomes readable or the stability timeout elapses, then
    forwards stable files to ``callback``.
    """

    def __init__(self, callback: FileReadyCallback) -> None:
        super().__init__()
        self.callback = callback

    def can_access_file(self, path: str) -> bool:
        """Return ``True`` if ``path`` can currently be opened for reading."""
        try:
            with open(path, "rb"):
                return True
        except Exception:
            return False

    def wait_for_file_stable(
        self,
        path: str,
        timeout_seconds: int = FILE_STABILITY_TIMEOUT_SECONDS,
    ) -> bool:
        """Block until ``path`` is readable, or ``timeout_seconds`` elapses.

        Returns ``True`` once the file can be opened, ``False`` on timeout.  The
        loop tolerates the file transiently not existing yet and being locked by
        the writing process, polling every
        ``FILE_STABILITY_POLL_SECONDS`` -- identical to the original.
        """
        start_time = time.time()

        while True:
            if not os.path.exists(path):
                if time.time() - start_time > timeout_seconds:
                    return False
                time.sleep(FILE_STABILITY_POLL_SECONDS)
                continue

            try:
                with open(path, "rb"):
                    pass
                return True
            except PermissionError:
                pass
            except OSError:
                print(f"FILE BUSY: {path}")

            if time.time() - start_time > timeout_seconds:
                print(f"TIMEOUT WAITING FOR FILE: {path}")
                return False

            time.sleep(FILE_STABILITY_POLL_SECONDS)

    def on_created(self, event) -> None:
        """Handle a watchdog creation event: wait for stability, then report."""
        if event.is_directory:
            return

        path = event.src_path
        print("EVENT DETECTED:", path)

        stable = self.wait_for_file_stable(path)
        if not stable:
            print(f"[WARNING] File did not become stable: {path}")
            return
        self.callback(path)


class FolderWatcher:
    """Owns the watchdog ``Observer`` lifecycle for a single watched folder.

    Encapsulates the start/stop bookkeeping that was previously inlined in the
    App, exposing a simple ``is_watching`` flag and ``start``/``stop`` methods.
    """

    def __init__(self, callback: FileReadyCallback) -> None:
        self._callback = callback
        self._observer: Optional[Observer] = None
        self.is_watching: bool = False

    def start(self, folder: str) -> None:
        """Begin watching ``folder`` (non-recursively) for new files."""
        event_handler = NewFileHandler(self._callback)
        self._observer = Observer()
        self._observer.schedule(event_handler, folder, recursive=False)
        self._observer.start()
        self.is_watching = True

    def stop(self) -> None:
        """Stop watching and join the observer thread if one is running."""
        if self._observer:
            self._observer.stop()
            self._observer.join()
            self._observer = None
        self.is_watching = False
