"""Settings and management tabs for Project Hedwig.

Contains the three configuration-oriented notebook tabs -- Config, Subjects and
Failed Uploads -- together with the small ``FailedUploadsStore`` that persists
``failed.json``.  The Home and Logs tabs remain in ``main.py`` because they are
tightly bound to the watcher and logger the App already owns.

Each tab is given a reference to the App (the controller) so it can reach the
shared configuration, logger and overlay launcher without re-implementing them,
keeping global state to a minimum while preserving the original behaviour.
"""

from __future__ import annotations

import json
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, TYPE_CHECKING

from constants import BATCH_CODES_CANVAS_HEIGHT, FAILED_PATH
from utils import resolve_path

if TYPE_CHECKING:  # Avoid a circular import at runtime; only needed for typing.
    from main import App


class FailedUploadsStore:
    """Loads and persists the list of failed uploads in ``failed.json``.

    The on-disk format (a list of dicts keyed by ``path``) is unchanged, so
    existing ``failed.json`` files continue to load.
    """

    def __init__(self, failed_path: str = FAILED_PATH) -> None:
        self.failed_path = failed_path
        self.items: list[dict[str, Any]] = []

    def load(self) -> list[dict[str, Any]]:
        """Read failed-upload entries from disk, tolerating a missing file."""
        try:
            with open(self.failed_path, "r", encoding="utf-8") as handle:
                self.items = json.load(handle)
        except Exception:
            self.items = []
        return self.items

    def save(self) -> None:
        """Persist the current failed-upload entries, swallowing IO errors.

        Errors are intentionally ignored (as in the original) so a transient
        write failure never interrupts the upload workflow.
        """
        try:
            with open(self.failed_path, "w", encoding="utf-8") as handle:
                json.dump(self.items, handle, indent=2)
        except Exception:
            pass


class ConfigTab:
    """The Config tab: watch folder, Drive root, auto-open and batch codes."""

    def __init__(self, notebook: ttk.Notebook, app: "App") -> None:
        self._app = app
        self._config = app.configuration
        self.batch_entries: dict[str, tk.StringVar] = {}

        config_tab = ttk.Frame(notebook)
        notebook.add(config_tab, text="Config")

        # --- Core config form (watch folder, drive root, auto-open) ---
        config_form = ttk.Frame(config_tab)
        config_form.pack(fill="x", padx=10, pady=(10, 0))

        ttk.Label(config_form, text="Watch folder:").grid(
            row=0, column=0, sticky="w"
        )
        self.watch_folder_var = tk.StringVar(
            value=self._config.get("watch_folder", "")
        )
        ttk.Entry(
            config_form, textvariable=self.watch_folder_var, width=60
        ).grid(row=0, column=1, sticky="ew")
        ttk.Button(
            config_form, text="Browse", command=self.browse_folder_from_config
        ).grid(row=0, column=2, padx=6)

        ttk.Label(config_form, text="Drive root folder ID:").grid(
            row=1, column=0, sticky="w"
        )
        self.drive_root_var = tk.StringVar(
            value=self._config.get("drive_root_folder_id", "")
        )
        ttk.Entry(
            config_form, textvariable=self.drive_root_var, width=60
        ).grid(row=1, column=1, sticky="ew", columnspan=2)

        ttk.Label(config_form, text="Auto-open overlay:").grid(
            row=2, column=0, sticky="w"
        )
        self.auto_open_var = tk.BooleanVar(
            value=self._config.get("auto_open_overlay", True)
        )
        ttk.Checkbutton(config_form, variable=self.auto_open_var).grid(
            row=2, column=1, sticky="w"
        )

        # --- Batch codes editor (scrollable) ---
        ttk.Label(
            config_tab, text="Batch codes (change code for each batch)"
        ).pack(anchor="w", padx=10, pady=(8, 0))

        batch_container = ttk.Frame(config_tab)
        batch_container.pack(fill="both", expand=False, padx=10, pady=6)

        batch_canvas = tk.Canvas(batch_container, height=BATCH_CODES_CANVAS_HEIGHT)
        batch_scrollbar = ttk.Scrollbar(
            batch_container, orient="vertical", command=batch_canvas.yview
        )
        batch_frame = ttk.Frame(batch_canvas)
        batch_frame.bind(
            "<Configure>",
            lambda event: batch_canvas.configure(
                scrollregion=batch_canvas.bbox("all")
            ),
        )
        batch_canvas.create_window((0, 0), window=batch_frame, anchor="nw")
        batch_canvas.configure(yscrollcommand=batch_scrollbar.set)
        batch_canvas.pack(side="left", fill="both", expand=True)
        batch_scrollbar.pack(side="right", fill="y")

        for row_index, (batch_name, batch_code) in enumerate(
            self._config.get("batch_codes", {}).items()
        ):
            ttk.Label(batch_frame, text=batch_name + ":").grid(
                row=row_index, column=0, sticky="w", padx=(0, 6)
            )
            code_var = tk.StringVar(value=batch_code)
            ttk.Entry(batch_frame, textvariable=code_var, width=40).grid(
                row=row_index, column=1, sticky="w"
            )
            self.batch_entries[batch_name] = code_var

        # --- Save / reload buttons ---
        button_frame = ttk.Frame(config_tab)
        button_frame.pack(fill="x", padx=10, pady=6)
        ttk.Button(
            button_frame, text="Save Config", command=self.save_config_from_form
        ).pack(side="left")
        ttk.Button(
            button_frame, text="Reload Config", command=self.reload_config_form
        ).pack(side="left", padx=6)

        # --- Service account info display ---
        sa_frame = ttk.Frame(config_tab)
        sa_frame.pack(fill="x", padx=10, pady=(6, 12))
        ttk.Label(sa_frame, text="Service account:").grid(
            row=0, column=0, sticky="w"
        )
        self.sa_email_var = tk.StringVar(value="(not loaded)")
        ttk.Label(sa_frame, textvariable=self.sa_email_var).grid(
            row=0, column=1, sticky="w"
        )
        ttk.Button(
            sa_frame, text="Refresh SA info", command=self.reload_sa_info
        ).grid(row=0, column=2, padx=6)

    def browse_folder(self) -> None:
        """Backward-compatible alias that opens the config folder browser."""
        self.browse_folder_from_config()

    def browse_folder_from_config(self) -> None:
        """Prompt for a watch folder and store it in the form field."""
        chosen = filedialog.askdirectory(
            initialdir=self.watch_folder_var.get() or os.path.expanduser("~")
        )
        if chosen:
            self.watch_folder_var.set(chosen)

    def save_config_from_form(self) -> None:
        """Collect all form values and persist them to ``config.json``."""
        self._config["watch_folder"] = self.watch_folder_var.get()
        self._config["drive_root_folder_id"] = self.drive_root_var.get()
        self._config["batch_codes"] = {
            batch_name: code_var.get()
            for batch_name, code_var in self.batch_entries.items()
        }
        self._config["auto_open_overlay"] = bool(self.auto_open_var.get())
        self._app.save_config()
        messagebox.showinfo("Saved", "Configuration saved to config.json")
        # Refresh SA info in case service_account_key changed.
        try:
            self.reload_sa_info()
        except Exception:
            pass

    def reload_config_form(self) -> None:
        """Reload ``config.json`` from disk and refresh all form fields."""
        self._config.load()
        self.watch_folder_var.set(self._config.get("watch_folder", ""))
        self.drive_root_var.set(self._config.get("drive_root_folder_id", ""))
        self.auto_open_var.set(self._config.get("auto_open_overlay", True))
        for batch_name, code_var in self.batch_entries.items():
            code_var.set(self._config.get("batch_codes", {}).get(batch_name, ""))
        messagebox.showinfo("Reloaded", "Configuration reloaded")
        try:
            self.reload_sa_info()
        except Exception:
            pass

    def reload_sa_info(self) -> None:
        """Display the service-account email from the configured key file.

        The OAuth flow does not require this key; the field is informational and
        preserved from the original UI.
        """
        key_path = self._config.get("service_account_key")
        if not key_path:
            self.sa_email_var.set("(not configured)")
            return
        key_path = resolve_path(key_path, self._app.root_dir)
        try:
            with open(key_path, "r", encoding="utf-8") as handle:
                key_data = json.load(handle)
            email = (
                key_data.get("client_email")
                or key_data.get("client_id")
                or "(unknown)"
            )
            self.sa_email_var.set(email)
        except Exception:
            self.sa_email_var.set("(key not readable)")


class SubjectsTab:
    """The Subjects tab: manage the global list of subjects."""

    def __init__(self, notebook: ttk.Notebook, app: "App") -> None:
        self._app = app
        self._config = app.configuration

        subjects_tab = ttk.Frame(notebook)
        notebook.add(subjects_tab, text="Subjects")

        self.subjects_listbox = tk.Listbox(subjects_tab, height=12)
        self.subjects_listbox.pack(fill="both", expand=True, padx=10, pady=(10, 5))

        add_frame = ttk.Frame(subjects_tab)
        add_frame.pack(fill="x", padx=10, pady=5)

        for subject in self._config.get("subjects", []):
            self.subjects_listbox.insert("end", subject)

        ttk.Label(add_frame, text="New Subject:").pack(side="left")
        self.new_subject_var = tk.StringVar()
        ttk.Entry(
            add_frame, textvariable=self.new_subject_var, width=30
        ).pack(side="left", padx=5)

        subject_button_frame = ttk.Frame(subjects_tab)
        subject_button_frame.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(
            subject_button_frame, text="Add Subject", command=self.add_subject
        ).pack(side="left")
        ttk.Button(
            subject_button_frame,
            text="Delete Selected",
            command=self.delete_subject,
        ).pack(side="left", padx=5)
        ttk.Button(
            subject_button_frame, text="Save Subjects", command=self.save_subjects
        ).pack(side="left", padx=5)

    def add_subject(self) -> None:
        """Add the entered subject to the list, rejecting blanks/duplicates."""
        subject = self.new_subject_var.get().strip()
        if not subject:
            messagebox.showwarning(
                "Invalid Subject", "Please enter a subject name."
            )
            return
        existing = list(self.subjects_listbox.get(0, tk.END))
        if subject in existing:
            messagebox.showwarning(
                "Duplicate Subject", f'"{subject}" already exists.'
            )
            return
        self.subjects_listbox.insert(tk.END, subject)
        self.new_subject_var.set("")

    def delete_subject(self) -> None:
        """Delete the selected subject after user confirmation."""
        selected = self.subjects_listbox.curselection()
        if not selected:
            messagebox.showwarning(
                "No Selection", "Please select a subject to delete."
            )
            return
        index = selected[0]
        subject = self.subjects_listbox.get(index)
        if not messagebox.askyesno("Confirm Delete", f"Delete subject '{subject}'?"):
            return
        self.subjects_listbox.delete(index)

    def save_subjects(self) -> None:
        """Persist the current subject list to ``config.json``."""
        self._config["subjects"] = list(self.subjects_listbox.get(0, tk.END))
        self._app.save_config()
        messagebox.showinfo("Saved", "Subjects saved successfully.")


class FailedUploadsTab:
    """The Failed Uploads tab: review, retry or scrap failed uploads."""

    def __init__(self, notebook: ttk.Notebook, app: "App") -> None:
        self._app = app
        self._store = app.failed_uploads

        failed_tab = ttk.Frame(notebook)
        notebook.add(failed_tab, text="Failed Uploads")

        self.failed_listbox = tk.Listbox(failed_tab, height=10)
        self.failed_listbox.pack(fill="both", expand=True, padx=10, pady=8)

        button_frame = ttk.Frame(failed_tab)
        button_frame.pack(pady=6)
        ttk.Button(
            button_frame, text="Retry Selected", command=self.retry_selected_failed
        ).pack(side="left", padx=6)
        ttk.Button(
            button_frame, text="Scrap Selected", command=self.scrap_selected_failed
        ).pack(side="left")

        self.refresh()

    def refresh(self) -> None:
        """Reload failed uploads from disk and repopulate the listbox."""
        self._store.load()
        self.failed_listbox.delete(0, "end")
        for item in self._store.items:
            self.failed_listbox.insert("end", item.get("path"))

    def scrap_selected_failed(self) -> None:
        """Remove the selected failed upload and persist the change."""
        selection = self.failed_listbox.curselection()
        if not selection:
            return
        item = self._store.items.pop(selection[0])
        self._store.save()
        self.refresh()
        self._app.logger.log("FAILED_SCRAPPED", {"path": item.get("path")})

    def retry_selected_failed(self) -> None:
        """Reopen the upload overlay for the selected failed upload."""
        selection = self.failed_listbox.curselection()
        if not selection:
            return
        item = self._store.items[selection[0]]
        try:
            self._app.launch_overlay(item.get("path"))
        except Exception:
            pass
