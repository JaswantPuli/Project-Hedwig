"""Project Hedwig -- entry point and application controller.

Project Hedwig is a Windows/Tkinter desktop application that watches a folder
for exported lecture material and, on detecting a new file, prompts a coordinator
for Course/Grade/Batch/Subject before uploading the file into a fixed Google
Drive folder hierarchy.

This module hosts the :class:`App` controller, which wires the focused modules
together (configuration, logging, sounds, Drive access, folder watching, the
upload overlay and the settings tabs) and owns the Home and Logs tabs.  The
behaviour is identical to the original single-file implementation; only the
structure has changed.
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from datetime import UTC
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import audio
from config import ConfigManager
from constants import (
    APP_VERSION,
    CONFIG_PATH,
    DATE_FOLDER_FORMAT,
    DRIVE_ROOT_FOLDER_NAME,
    DUPLICATE_EVENT_WINDOW_SECONDS,
    FAILED_PATH,
    LOGS_PATH,
    MAX_LOG_LINES,
    MONTH_YEAR_FORMAT,
    ROOT,
    WINDOW_GEOMETRY,
)
from config import DEFAULT_CONFIG
from drive import DriveClient
from logger import Logger
from overlay import UploadOverlay
from settings import (
    ConfigTab,
    FailedUploadsStore,
    FailedUploadsTab,
    SubjectsTab,
)
from utils import ensure_file
from watcher import FolderWatcher


class App:
    """Application controller: owns shared services and the notebook UI.

    The controller deliberately keeps only the state that must be shared across
    tabs (configuration, logger, failed-upload store, Drive client and watcher).
    The Config/Subjects/Failed tabs live in :mod:`settings`; the overlay lives in
    :mod:`overlay`; this class provides the small callbacks those pieces need.
    """

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root_dir = ROOT
        root.title(f"Hedwig {APP_VERSION}")
        root.geometry(WINDOW_GEOMETRY)

        # --- Shared services ---
        self.configuration = ConfigManager(CONFIG_PATH)
        self.configuration.load()

        self.logger = Logger(LOGS_PATH)
        self.logger.load()
        self.logger.on_change = self._refresh_logs_view
        # Persist the CONFIG_SAVED log entry on every save, as before.
        self.configuration.on_saved = self.logger.log

        self.failed_uploads = FailedUploadsStore()

        self.drive_client = DriveClient(
            log=self.logger.log,
            on_auth_error=lambda message: messagebox.showerror(
                "Drive auth failed", message
            ),
        )

        self.watcher = FolderWatcher(self.on_new_file_detected)

        # Tracks recent file events to suppress duplicate watchdog notifications.
        self.recent_files: dict[str, float] = {}

        # Tab controllers created in _build_ui.
        self.config_tab: ConfigTab
        self.subjects_tab: SubjectsTab
        self.failed_tab: FailedUploadsTab

        self._build_ui()

    # ------------------------------------------------------------------
    # Persistence helpers (thin proxies kept for the tabs' convenience)
    # ------------------------------------------------------------------
    def save_config(self) -> None:
        """Persist the current configuration to ``config.json``."""
        self.configuration.save()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        """Create the notebook and all tabs."""
        notebook = ttk.Notebook(self.root)
        self.notebook = notebook
        notebook.pack(fill="both", expand=True)

        # Home tab: start/stop the watcher.
        home = ttk.Frame(notebook)
        notebook.add(home, text="Home")
        self.start_button = ttk.Button(
            home, text="Start Watcher", command=self.toggle_watcher
        )
        self.start_button.pack(pady=30)

        # Config / Subjects tabs (delegated to settings module).
        self.config_tab = ConfigTab(notebook, self)
        self.subjects_tab = SubjectsTab(notebook, self)

        # Logs tab.
        logs_tab = ttk.Frame(notebook)
        self.logs_tab = logs_tab
        notebook.add(logs_tab, text="Logs")
        self.logs_text = tk.Text(logs_tab)
        self.logs_text.pack(fill="both", expand=True, padx=10, pady=8)
        self._refresh_logs_view()
        ttk.Button(
            logs_tab, text="Download Logs (JSON)", command=self.download_logs
        ).pack(pady=6)
        try:
            notebook.bind("<<NotebookTabChanged>>", self.on_tab_changed)
        except Exception:
            pass

        # Failed Uploads tab (delegated to settings module).
        self.failed_tab = FailedUploadsTab(notebook, self)

    # ------------------------------------------------------------------
    # Logs view
    # ------------------------------------------------------------------
    def _refresh_logs_view(self) -> None:
        """Render the most recent log entries into the Logs tab text widget."""
        if not hasattr(self, "logs_text"):
            return
        self.logs_text.delete("1.0", "end")
        for entry in self.logger.entries[-MAX_LOG_LINES:]:
            self.logs_text.insert(
                "end",
                f"[{entry['time']}] {entry['level']}: "
                f"{json.dumps(entry['payload'])}\n",
            )
        try:
            self.logs_text.see("end")
            self.logs_text.update_idletasks()
        except Exception:
            pass

    def on_tab_changed(self, event: "tk.Event") -> None:
        """Refresh and scroll the Logs tab when it becomes the active tab."""
        try:
            selected = event.widget.nametowidget(event.widget.select())
            if selected == getattr(self, "logs_tab", None):
                self._refresh_logs_view()
                try:
                    self.logs_text.see("end")
                except Exception:
                    pass
        except Exception:
            pass

    def download_logs(self) -> None:
        """Save the full log history to a user-chosen JSON file."""
        path = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("JSON", "*.json")]
        )
        if path:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(self.logger.entries, handle, indent=2)
            messagebox.showinfo("Saved", f"Logs saved to {path}")

    # ------------------------------------------------------------------
    # Watcher control
    # ------------------------------------------------------------------
    def toggle_watcher(self) -> None:
        """Start the watcher if stopped, or stop it if running."""
        if self.watcher.is_watching:
            self.stop_watcher()
        else:
            self.start_watcher()

    def start_watcher(self) -> None:
        """Validate the watch folder, persist config, and start watching."""
        folder = (
            self.config_tab.watch_folder_var.get()
            or self.configuration.get("watch_folder")
        )
        if not folder or not os.path.isdir(folder):
            messagebox.showerror("Error", "Please select a valid watch folder")
            return
        self.configuration["watch_folder"] = folder
        # Also persist the Drive root from the form, matching the original.
        self.configuration["drive_root_folder_id"] = (
            self.config_tab.drive_root_var.get()
        )
        self.save_config()

        self.watcher.start(folder)
        self.start_button.config(text="Stop Watcher")
        self.logger.log("WATCHER_STARTED", {"folder": folder})

    def stop_watcher(self) -> None:
        """Stop the folder watcher and reset the Home button."""
        self.watcher.stop()
        self.start_button.config(text="Start Watcher")
        self.logger.log("WATCHER_STOPPED", {})

    # ------------------------------------------------------------------
    # New-file handling and overlay
    # ------------------------------------------------------------------
    def on_new_file_detected(self, path: str) -> None:
        """Handle a stable new file: dedupe, log, chime, then open the overlay.

        Called from the watchdog thread.  A repeat event for the same path
        within ``DUPLICATE_EVENT_WINDOW_SECONDS`` is ignored to absorb the
        multiple events watchdog can emit for a single file.
        """
        now = time.time()

        if path in self.recent_files:
            if now - self.recent_files[path] < DUPLICATE_EVENT_WINDOW_SECONDS:
                print("DUPLICATE EVENT IGNORED:", path)
                return

        self.recent_files[path] = now

        self.logger.log("FILE_DETECTED", {"path": path})
        try:
            audio.play_newfile_sound()
        except Exception:
            pass
        if self.configuration.get("auto_open_overlay", True):
            # Marshal UI work back onto the Tk main thread.
            self.root.after(50, lambda: self.launch_overlay(path))

    def launch_overlay(self, file_path: str) -> None:
        """Open the upload-metadata overlay for ``file_path``."""
        UploadOverlay(
            self.root,
            self.configuration,
            file_path,
            self.start_upload_thread,
        )

    def start_upload_thread(
        self,
        path: str,
        batch: str,
        grade: str,
        subject: str,
        course: str,
        window: tk.Toplevel,
    ) -> None:
        """Remember the selection, close the overlay, and upload off-thread."""
        self.configuration["last_selection"] = {
            "course": course,
            "grade": grade,
            "batch": batch,
            "subject": subject,
        }
        self.save_config()

        window.destroy()
        thread = threading.Thread(
            target=self.upload_process,
            args=(path, batch, grade, subject, course),
            daemon=True,
        )
        thread.start()

    # ------------------------------------------------------------------
    # Upload pipeline
    # ------------------------------------------------------------------
    def upload_process(
        self,
        path: str,
        batch: str,
        grade: str,
        subject: str,
        course: str,
    ) -> None:
        """Build the Drive folder hierarchy and upload ``path`` into it.

        On authentication failure the upload is aborted (``UPLOAD_ABORTED_AUTH``);
        on any other failure the file is recorded in the failed-uploads store for
        later retry (``UPLOAD_ERROR``).  Both paths trigger the attention beep.
        """
        try:
            self.drive_client.ensure_service()
        except Exception as error:
            self.logger.log("UPLOAD_ABORTED_AUTH", {"error": str(error)})
            audio.beep_for_error()
            return

        # Folder path:
        #   Kothapet / course / grade / batch_code / Month Year / subject / Date
        try:
            parent = self.configuration.get("drive_root_folder_id") or None
            parent = self.drive_client.find_or_create_folder(
                DRIVE_ROOT_FOLDER_NAME, parent
            )
            parent = self.drive_client.find_or_create_folder(course, parent)
            parent = self.drive_client.find_or_create_folder(grade, parent)

            batch_codes = self.configuration.get("batch_codes", {})
            batch_code = batch_codes.get(batch, batch)
            parent = self.drive_client.find_or_create_folder(batch_code, parent)

            month_year = datetime.now().strftime(MONTH_YEAR_FORMAT)
            parent = self.drive_client.find_or_create_folder(month_year, parent)
            parent = self.drive_client.find_or_create_folder(subject, parent)

            date_str = datetime.now().strftime(DATE_FOLDER_FORMAT)
            parent = self.drive_client.find_or_create_folder(date_str, parent)

            # Validate the destination folder is reachable before uploading;
            # this call raises if the folder is inaccessible.
            self.drive_client.get_folder_info(parent)

            uploaded = self.drive_client.upload_file(path, parent)
            self.logger.log(
                "FILE_UPLOADED", {"path": path, "fileId": uploaded.get("id")}
            )
            try:
                audio.play_success_sound()
            except Exception:
                pass
        except Exception as error:
            import traceback

            traceback.print_exc()

            self.logger.log("UPLOAD_ERROR", {"path": path, "error": str(error)})
            try:
                audio.play_error_sound()
            except Exception:
                pass
            self._record_failed_upload(path, batch, grade, subject, course, error)
            audio.beep_for_error()

    def _record_failed_upload(
        self,
        path: str,
        batch: str,
        grade: str,
        subject: str,
        course: str,
        error: Exception,
    ) -> None:
        """Persist (or update) a failed-upload entry and refresh the UI.

        An existing entry for the same path is updated in place with a bumped
        retry count; otherwise a new entry is appended -- identical to the
        original bookkeeping.
        """
        try:
            existing = None
            for entry in self.failed_uploads.items:
                if entry.get("path") == path:
                    existing = entry
                    break

            now_iso = datetime.now(UTC).isoformat()
            if existing:
                existing["batch"] = batch
                existing["grade"] = grade
                existing["subject"] = subject
                existing["course"] = course
                existing["last_error"] = str(error)
                existing["last_failed_at"] = now_iso
                existing["retries"] = existing.get("retries", 1) + 1
            else:
                self.failed_uploads.items.append(
                    {
                        "path": path,
                        "batch": batch,
                        "grade": grade,
                        "subject": subject,
                        "course": course,
                        "error": str(error),
                        "last_failed_at": now_iso,
                        "retries": 1,
                    }
                )
            self.failed_uploads.save()
            try:
                self.failed_tab.refresh()
            except Exception:
                pass
        except Exception:
            pass


def main() -> None:
    """Create data files if needed, build the UI, and run the Tk main loop."""
    ensure_file(CONFIG_PATH, DEFAULT_CONFIG)
    ensure_file(LOGS_PATH, [])
    ensure_file(FAILED_PATH, [])

    print("ROOT =", ROOT)
    print("CONFIG =", CONFIG_PATH)

    root = tk.Tk()
    app = App(root)
    root.protocol(
        "WM_DELETE_WINDOW", lambda: (app.stop_watcher(), root.destroy())
    )
    root.mainloop()


if __name__ == "__main__":
    main()
