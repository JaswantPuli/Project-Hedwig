"""The upload-metadata overlay window for Project Hedwig.

When a stable new file is detected, this topmost, modal overlay asks the
coordinator to confirm the Course, Grade, Batch and Subject before uploading.
The Grade/Batch/Subject option lists cascade from the chosen Course according to
``course_rules`` in the configuration, and the previous selection is restored
where it is still valid -- behaviour preserved exactly from the original
``show_overlay``.
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk
from typing import Callable

from config import ConfigManager
from constants import GRADE_OPTIONS, OVERLAY_GEOMETRY

# Called with (file_path, batch, grade, subject, course, overlay_window) when the
# user confirms the upload.
UploadRequestCallback = Callable[[str, str, str, str, str, tk.Toplevel], None]


class UploadOverlay:
    """Builds and manages the metadata-confirmation overlay for one file.

    The cascading option menus are driven by two trace callbacks:
    ``_update_course_rules`` rebuilds the grade list when the course changes, and
    ``_update_grade_options`` rebuilds the batch/subject lists when the grade
    changes -- each preferring the previously saved selection when it remains
    valid.
    """

    def __init__(
        self,
        root: tk.Tk,
        configuration: ConfigManager,
        file_path: str,
        on_upload: UploadRequestCallback,
    ) -> None:
        self._root = root
        self._config = configuration
        self._file_path = file_path
        self._on_upload = on_upload
        self._build()

    def _build(self) -> None:
        """Construct the overlay widgets and wire up the cascading menus."""
        top = tk.Toplevel(self._root)
        top.title("Upload file")
        top.attributes("-topmost", True)
        top.grab_set()
        top.geometry(OVERLAY_GEOMETRY)

        ttk.Label(
            top, text=f"File: {os.path.basename(self._file_path)}"
        ).pack(pady=6)

        # Option sources (fall back to sensible defaults if config omits them).
        batch_options = list(self._config.get("batch_codes", {}).keys())
        grade_options = GRADE_OPTIONS
        subject_options = self._config.get(
            "subjects",
            [
                "Maths",
                "Physics",
                "Chemistry",
                "English",
                "Sanskrit",
                "Botany",
                "Zoology",
                "Biology",
            ],
        )
        course_options = self._config.get("courses", ["JEE", "NEET"])

        # Previously confirmed selection, restored where still valid.
        last_selection = self._config.get("last_selection", {})
        saved_grade = last_selection.get("grade", "")
        saved_batch = last_selection.get("batch", "")
        saved_subject = last_selection.get("subject", "")

        form_frame = ttk.Frame(top)
        form_frame.pack(pady=6, padx=10, fill="x")

        ttk.Label(form_frame, text="Course").grid(row=0, column=0, sticky="w")
        course_var = tk.StringVar(
            value=last_selection.get("course", course_options[0])
        )
        course_menu = ttk.OptionMenu(
            form_frame, course_var, course_options[0], *course_options
        )
        course_menu.grid(row=0, column=1, sticky="ew")

        ttk.Label(form_frame, text="Grade").grid(row=1, column=0, sticky="w")
        grade_var = tk.StringVar(
            value=last_selection.get("grade", grade_options[0])
        )
        grade_menu = ttk.OptionMenu(
            form_frame, grade_var, grade_options[0], *grade_options
        )
        grade_menu.grid(row=1, column=1, sticky="ew")

        ttk.Label(form_frame, text="Batch").grid(row=2, column=0, sticky="w")
        batch_var = tk.StringVar(
            value=last_selection.get(
                "batch", batch_options[0] if batch_options else ""
            )
        )
        batch_menu = ttk.OptionMenu(
            form_frame, batch_var, batch_options[0], *batch_options
        )
        batch_menu.grid(row=2, column=1, sticky="ew")

        ttk.Label(form_frame, text="Subject").grid(row=3, column=0, sticky="w")
        subject_var = tk.StringVar(
            value=last_selection.get(
                "subject", subject_options[0] if subject_options else ""
            )
        )
        subject_menu = ttk.OptionMenu(
            form_frame, subject_var, subject_options[0], *subject_options
        )
        subject_menu.grid(row=3, column=1, sticky="ew")

        def update_grade_options(*_args) -> None:
            """Rebuild batch and subject menus for the current course/grade."""
            course = course_var.get()
            grade = grade_var.get()

            rules = self._config.get("course_rules", {})
            grade_data = rules.get(course, {}).get(grade, {})
            batches = grade_data.get("batches", [])
            subjects = grade_data.get("subjects", [])

            # Batch menu: prefer the saved batch when it is still valid.
            if saved_batch in batches:
                batch_var.set(saved_batch)
            elif batches:
                batch_var.set(batches[0])
            else:
                batch_var.set("")
            batch_menu["menu"].delete(0, "end")
            for item in batches:
                batch_menu["menu"].add_command(
                    label=item, command=lambda value=item: batch_var.set(value)
                )

            # Subject menu: prefer the saved subject when it is still valid.
            if saved_subject in subjects:
                subject_var.set(saved_subject)
            elif subjects:
                subject_var.set(subjects[0])
            else:
                subject_var.set("")
            subject_menu["menu"].delete(0, "end")
            for item in subjects:
                subject_menu["menu"].add_command(
                    label=item, command=lambda value=item: subject_var.set(value)
                )

        def update_course_rules(*_args) -> None:
            """Rebuild the grade menu for the current course, then cascade."""
            course = course_var.get()
            rules = self._config.get("course_rules", {})
            grades = list(rules.get(course, {}).keys())

            if saved_grade in grades:
                grade_var.set(saved_grade)
            elif grades:
                grade_var.set(grades[0])
            else:
                grade_var.set("")

            grade_menu["menu"].delete(0, "end")
            for item in grades:
                grade_menu["menu"].add_command(
                    label=item, command=lambda value=item: grade_var.set(value)
                )

            update_grade_options()

        course_var.trace_add("write", update_course_rules)
        grade_var.trace_add("write", update_grade_options)

        saved_course = last_selection.get("course", "")
        if saved_course in course_options:
            course_var.set(saved_course)

        # Diagnostic output retained from the original for parity with existing
        # troubleshooting workflows.
        print("LAST:", last_selection)
        print(
            course_var.get(),
            grade_var.get(),
            batch_var.get(),
            subject_var.get(),
        )

        update_course_rules()

        for column in range(2):
            form_frame.grid_columnconfigure(column, weight=1)

        ttk.Button(
            top,
            text="Upload",
            command=lambda: self._on_upload(
                self._file_path,
                batch_var.get(),
                grade_var.get(),
                subject_var.get(),
                course_var.get(),
                top,
            ),
        ).pack(pady=10)
        ttk.Button(top, text="Cancel", command=top.destroy).pack()
