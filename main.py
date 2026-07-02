APP_VERSION = "0.1.0"
from logging import info
import os
import json
from os import path
import threading
import time
from datetime import datetime, UTC
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import traceback

# Watchdog for filesystem events
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# Google Drive API
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
import os.path

import winsound


import sys

if getattr(sys, "frozen", False):
    ROOT = os.path.dirname(sys.executable)
else:
    ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(ROOT, 'config.json')
LOGS_PATH = os.path.join(ROOT, 'logs.json')
FAILED_PATH = os.path.join(ROOT, 'failed.json')

SCOPES = ['https://www.googleapis.com/auth/drive']


def ensure_file(path, default):
    if not os.path.exists(path):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(default, f, indent=2)


DEFAULT_CONFIG = {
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
    "LN5": "LN5_CODE"
  },
  "subjects": [
    "Maths",
    "Physics",
    "Chemistry",
    "English",
    "Sanskrit",
    "Botany",
    "Zoology",
    "Biology"
  ],
  "courses": [
    "JEE",
    "NEET"
  ],
  "course_rules": {
    "JEE": {
      "11": {
        "batches": [
          "AJ1",
          "AJ2",
          "AJ3",
          "AJ4",
          "AJ5"
        ],
        "subjects": [
          "Maths",
          "Physics",
          "Chemistry"
        ]
      },
      "12": {
        "batches": [
          "LJ1",
          "LJ2",
          "LJ3",
          "LJ4",
          "LJ5"
        ],
        "subjects": [
          "Maths",
          "Physics",
          "Chemistry"
        ]
      }
    },
    "NEET": {
      "11": {
        "batches": [
          "AN1",
          "AN2",
          "AN3",
          "AN4",
          "AN5"
        ],
        "subjects": [
          "Physics",
          "Chemistry",
          "Botany",
          "Zoology",
          "Biology"
        ]
      },
      "12": {
        "batches": [
          "LN1",
          "LN2",
          "LN3",
          "LN4",
          "LN5"
        ],
        "subjects": [
          "Physics",
          "Chemistry",
          "Botany",
          "Zoology",
          "Biology"
        ]
      }
    }
  },
  "drive_root_folder_id": "1ZApXDSBb9maMw4Ik1etpgrDInZNdG-LB",
  "last_selection": {
    "course": "NEET",
    "grade": "12",
    "batch": "LN3",
    "subject": "Biology"
  }

}

print("ROOT =", ROOT)
print("CONFIG =", CONFIG_PATH)
ensure_file(CONFIG_PATH, DEFAULT_CONFIG)
ensure_file(LOGS_PATH, [])
ensure_file(FAILED_PATH, [])


class App:
    def __init__(self, root):
        self.root = root
        root.title(f"Hedwig {APP_VERSION}")
        root.geometry('800x550')

        self.config = self.load_config()
        self.logs = self.load_logs()

        self.drive_service = None
        self.observer = None
        self.watching = False
        self.recent_files = {}

        self.selected_file = None

        self._build_ui()

    def load_config(self):
        with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)

    def save_config(self, new_conf=None):
        if new_conf is not None:
            self.config = new_conf
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump(self.config, f, indent=2)
        self.log('CONFIG_SAVED', {'config': self.config})

    def load_logs(self):
        with open(LOGS_PATH, 'r', encoding='utf-8') as f:
            try:
                return json.load(f)
            except Exception:
                return []

    def log(self, level, payload):
        entry = {
            'time': datetime.now(UTC).isoformat(),
            'level': level,
            'payload': payload
        }
        self.logs.append(entry)
        with open(LOGS_PATH, 'w', encoding='utf-8') as f:
            json.dump(self.logs, f, indent=2)
        # update UI logs view if present
        if hasattr(self, 'logs_text'):
            self.update_logs_text()

    # Sound helpers (Windows winsound)
    def _play_tone_sequence(self, seq):
        # seq: iterable of (freq, duration_ms)
        def _play():
            for f, d in seq:
                try:
                    if f <= 0:
                        time.sleep(d/1000.0)
                    else:
                        winsound.Beep(int(f), int(d))
                except Exception:
                    try:
                        winsound.MessageBeep()
                    except Exception:
                        pass
                # small gap
                time.sleep(0.05)
        t = threading.Thread(target=_play, daemon=True)
        t.start()

    def play_success_sound(self):
        # gentle two-tone rising/descending
        seq = [(784, 120), (988, 140), (0, 80), (988, 100)]
        self._play_tone_sequence(seq)

    def play_error_sound(self):
        # attention-grabbing: repeated lower-frequency beeps
        def _play_long():
            end = time.time() + 3.0
            while time.time() < end:
                try:
                    winsound.Beep(100, 100)
                except Exception:
                    try:
                        winsound.MessageBeep(winsound.MB_ICONHAND)
                    except Exception:
                        pass
                time.sleep(0.1)
        t = threading.Thread(target=_play_long, daemon=True)
        t.start()

    def play_newfile_sound(self):
        # short chime
        seq = [(1320, 80), (0, 30), (1760, 80)]
        self._play_tone_sequence(seq)

    def _build_ui(self):
        notebook = ttk.Notebook(self.root)
        self.notebook = notebook
        notebook.pack(fill='both', expand=True)

        # Home tab
        home = ttk.Frame(notebook)
        notebook.add(home, text='Home')

        self.start_btn = ttk.Button(home, text='Start Watcher', command=self.toggle_watcher)
        self.start_btn.pack(pady=30)
        # Note: watch folder is configured in the Config tab

        # Config tab
        config_tab = ttk.Frame(notebook)
        notebook.add(config_tab, text='Config')

        # Config form (watch folder, drive root, auto-open, batch codes)
        cfg_form = ttk.Frame(config_tab)
        cfg_form.pack(fill='x', padx=10, pady=(10, 0))
        ttk.Label(cfg_form, text='Watch folder:').grid(row=0, column=0, sticky='w')
        self.cfg_watch_var = tk.StringVar(value=self.config.get('watch_folder', ''))
        ttk.Entry(cfg_form, textvariable=self.cfg_watch_var, width=60).grid(row=0, column=1, sticky='ew')
        ttk.Button(cfg_form, text='Browse', command=self.browse_folder_from_config).grid(row=0, column=2, padx=6)

        ttk.Label(cfg_form, text='Drive root folder ID:').grid(row=1, column=0, sticky='w')
        self.cfg_drive_root_var = tk.StringVar(value=self.config.get('drive_root_folder_id', ''))
        ttk.Entry(cfg_form, textvariable=self.cfg_drive_root_var, width=60).grid(row=1, column=1, sticky='ew', columnspan=2)

        ttk.Label(cfg_form, text='Auto-open overlay:').grid(row=2, column=0, sticky='w')
        self.cfg_auto_var = tk.BooleanVar(value=self.config.get('auto_open_overlay', True))
        ttk.Checkbutton(cfg_form, variable=self.cfg_auto_var).grid(row=2, column=1, sticky='w')

        # Batch codes editor
        ttk.Label(
            config_tab,
            text='Batch codes (change code for each batch)'
        ).pack(anchor='w', padx=10, pady=(8, 0))

        # Scrollable container
        bc_container = ttk.Frame(config_tab)
        bc_container.pack(fill='both', expand=False, padx=10, pady=6)

        bc_canvas = tk.Canvas(
            bc_container,
            height=220
        )

        bc_scrollbar = ttk.Scrollbar(
            bc_container,
            orient='vertical',
            command=bc_canvas.yview
        )

        bc_frame = ttk.Frame(bc_canvas)

        bc_frame.bind(
            "<Configure>",
            lambda e: bc_canvas.configure(
                scrollregion=bc_canvas.bbox("all")
            )
        )

        bc_canvas.create_window(
            (0, 0),
            window=bc_frame,
            anchor='nw'
        )

        bc_canvas.configure(
            yscrollcommand=bc_scrollbar.set
        )

        bc_canvas.pack(
            side='left',
            fill='both',
            expand=True
        )

        bc_scrollbar.pack(
            side='right',
            fill='y'
        )

        self.batch_entries = {}

        r = 0

        for k, v in self.config.get('batch_codes', {}).items():
            ttk.Label(
                bc_frame,
                text=k + ':'
            ).grid(
                row=r,
                column=0,
                sticky='w',
                padx=(0, 6)
            )

            var = tk.StringVar(value=v)

            ttk.Entry(
                bc_frame,
                textvariable=var,
                width=40
            ).grid(
                row=r,
                column=1,
                sticky='w'
            )

            self.batch_entries[k] = var

            r += 1

        btn_frame = ttk.Frame(config_tab)
        btn_frame.pack(fill='x', padx=10, pady=6)
        ttk.Button(btn_frame, text='Save Config', command=self.save_config_from_form).pack(side='left')
        ttk.Button(btn_frame, text='Reload Config', command=self.reload_config_form).pack(side='left', padx=6)
        # Service account info display
        sa_frame = ttk.Frame(config_tab)
        sa_frame.pack(fill='x', padx=10, pady=(6,12))
        ttk.Label(sa_frame, text='Service account:').grid(row=0, column=0, sticky='w')
        self.sa_email_var = tk.StringVar(value='(not loaded)')
        ttk.Label(sa_frame, textvariable=self.sa_email_var).grid(row=0, column=1, sticky='w')
        ttk.Button(sa_frame, text='Refresh SA info', command=self.reload_sa_info).grid(row=0, column=2, padx=6)
        # Subjects tab
        subjects_tab = ttk.Frame(notebook)
        notebook.add(subjects_tab, text='Subjects')

        self.subjects_tab = subjects_tab
        # Subject list
        self.subjects_listbox = tk.Listbox(subjects_tab, height=12)
        self.subjects_listbox.pack(fill='both', expand=True, padx=10, pady=(10, 5))
        add_frame = ttk.Frame(subjects_tab)
        add_frame.pack(fill='x', padx=10, pady=5)
        subject_btn_frame = ttk.Frame(subjects_tab)

        # Load subjects into listbox
        for subject in self.config.get("subjects", []):
            self.subjects_listbox.insert("end", subject)

        # Add subject area

        ttk.Label(add_frame, text='New Subject:').pack(side='left')

        self.new_subject_var = tk.StringVar()
        ttk.Entry(
            add_frame,
            textvariable=self.new_subject_var,
            width=30
        ).pack(side='left', padx=5)

        # Buttons
        subject_btn_frame = ttk.Frame(subjects_tab)
        subject_btn_frame.pack(fill='x', padx=10, pady=(0, 10))

        ttk.Button(
            subject_btn_frame,
            text='Add Subject',
            command=self.add_subject
        ).pack(side='left')

        ttk.Button(
            subject_btn_frame,
            text='Delete Selected',
            command=self.delete_subject
        ).pack(side='left', padx=5)

        ttk.Button(
            subject_btn_frame,
            text='Save Subjects',
            command=self.save_subjects
        ).pack(side='left', padx=5)
        # Logs tab
        logs_tab = ttk.Frame(notebook)
        self.logs_tab = logs_tab
        notebook.add(logs_tab, text='Logs')
        self.logs_text = tk.Text(logs_tab)
        self.logs_text.pack(fill='both', expand=True, padx=10, pady=8)
        self.update_logs_text()
        ttk.Button(logs_tab, text='Download Logs (JSON)', command=self.download_logs).pack(pady=6)
        # bind tab change to auto-scroll latest logs when Logs tab is selected
        try:
            notebook.bind('<<NotebookTabChanged>>', self.on_tab_changed)
        except Exception:
            pass

        # Failed uploads tab
        failed_tab = ttk.Frame(notebook)
        notebook.add(failed_tab, text='Failed Uploads')
        self.failed_listbox = tk.Listbox(failed_tab, height=10)
        self.failed_listbox.pack(fill='both', expand=True, padx=10, pady=8)
        fbtns = ttk.Frame(failed_tab)
        fbtns.pack(pady=6)
        ttk.Button(fbtns, text='Retry Selected', command=self.retry_selected_failed).pack(side='left', padx=6)
        ttk.Button(fbtns, text='Scrap Selected', command=self.scrap_selected_failed).pack(side='left')
        self.load_failed_into_listbox()

    def update_logs_text(self):
        self.logs_text.delete('1.0', 'end')
        for e in self.logs[-200:]:
            self.logs_text.insert('end', f"[{e['time']}] {e['level']}: {json.dumps(e['payload'])}\n")
        try:
            # scroll to bottom so latest entries are visible
            self.logs_text.see('end')
            self.logs_text.update_idletasks()
        except Exception:
            pass

    def on_tab_changed(self, event):
        # when the user selects the Logs tab, refresh and show the latest entries
        try:
            selected = event.widget.nametowidget(event.widget.select())
            if selected == getattr(self, 'logs_tab', None):
                self.update_logs_text()
                try:
                    self.logs_text.see('end')
                except Exception:
                    pass
        except Exception:
            pass

    # Failed uploads management
    def load_failed_into_listbox(self):
        try:
            with open(FAILED_PATH, 'r', encoding='utf-8') as f:
                self.failed = json.load(f)
        except Exception:
            self.failed = []
        if hasattr(self, 'failed_listbox'):
            self.failed_listbox.delete(0, 'end')
            for item in self.failed:
                self.failed_listbox.insert('end', item.get('path'))

    def save_failed(self):
        try:
            with open(FAILED_PATH, 'w', encoding='utf-8') as f:
                json.dump(getattr(self, 'failed', []), f, indent=2)
        except Exception:
            pass

    def scrap_selected_failed(self):
        if not hasattr(self, 'failed'):
            return
        sel = self.failed_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        item = self.failed.pop(idx)
        self.save_failed()
        self.load_failed_into_listbox()
        self.log('FAILED_SCRAPPED', {'path': item.get('path')})

    def retry_selected_failed(self):
        if not hasattr(self, 'failed'):
            return
        sel = self.failed_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        item = self.failed[idx]
        path = item.get('path')
        # open overlay to retry
        try:
            self.show_overlay(path)
        except Exception:
            pass

    def browse_folder(self):
        # kept for backward compatibility; open config browser instead
        self.browse_folder_from_config()

    def browse_folder_from_config(self):
        p = filedialog.askdirectory(initialdir=self.cfg_watch_var.get() or os.path.expanduser('~'))
        if p:
            self.cfg_watch_var.set(p)

    def save_config_from_form(self):
        # collect values from form and persist to config.json
        self.config['watch_folder'] = self.cfg_watch_var.get()
        self.config['drive_root_folder_id'] = self.cfg_drive_root_var.get()
        # collect batch codes from entries
        bc = {}
        for k, var in self.batch_entries.items():
            bc[k] = var.get()
        self.config['batch_codes'] = bc
        self.config['auto_open_overlay'] = bool(self.cfg_auto_var.get())
        self.save_config()
        messagebox.showinfo('Saved', 'Configuration saved to config.json')
        # refresh SA info after saving service_account_key
        try:
            self.reload_sa_info()
        except Exception:
            pass

    def reload_config_form(self):
        # reload config from disk and update form fields
        self.config = self.load_config()
        self.cfg_watch_var.set(self.config.get('watch_folder',''))
        self.cfg_drive_root_var.set(self.config.get('drive_root_folder_id',''))
        self.cfg_auto_var.set(self.config.get('auto_open_overlay', True))
        # update batch codes
        for k, var in self.batch_entries.items():
            var.set(self.config.get('batch_codes', {}).get(k, ''))
        messagebox.showinfo('Reloaded', 'Configuration reloaded')
        try:
            self.reload_sa_info()
        except Exception:
            pass
    def add_subject(self):
        subject = self.new_subject_var.get().strip()

        if not subject:
            messagebox.showwarning(
                "Invalid Subject",
                "Please enter a subject name."
            )
            return

        existing = list(self.subjects_listbox.get(0, tk.END))

        if subject in existing:
            messagebox.showwarning(
                "Duplicate Subject",
                f'"{subject}" already exists.'
            )
            return

        self.subjects_listbox.insert(tk.END, subject)
        self.new_subject_var.set("")

    def delete_subject(self):
        selected = self.subjects_listbox.curselection()

        if not selected:
            messagebox.showwarning(
                "No Selection",
                "Please select a subject to delete."
            )
            return

        index = selected[0]
        subject = self.subjects_listbox.get(index)

        confirm = messagebox.askyesno(
            "Confirm Delete",
            f"Delete subject '{subject}'?"
        )

        if not confirm:
            return

        self.subjects_listbox.delete(index)

    def save_subjects(self):
        subjects = list(self.subjects_listbox.get(0, tk.END))

        self.config["subjects"] = subjects

        self.save_config()

        messagebox.showinfo(
            "Saved",
            "Subjects saved successfully."
        )

    def reload_sa_info(self):
        # attempt to read service account email from the configured key file
        key_path = self.config.get('service_account_key')
        if not key_path:
            self.sa_email_var.set('(not configured)')
            return
        if not os.path.isabs(key_path):
            key_path = os.path.join(ROOT, key_path)
        try:
            with open(key_path, 'r', encoding='utf-8') as f:
                d = json.load(f)
            email = d.get('client_email') or d.get('client_id') or '(unknown)'
            self.sa_email_var.set(email)
        except Exception:
            self.sa_email_var.set('(key not readable)')

    def save_config_from_editor(self):
        try:
            new_conf = json.loads(self.config_text.get('1.0', 'end'))
            self.save_config(new_conf)
            messagebox.showinfo('Saved', 'Configuration saved to config.json')
        except Exception as e:
            messagebox.showerror('Error', f'Invalid JSON: {e}')

    def reload_config_into_editor(self):
        self.config = self.load_config()
        self.config_text.delete('1.0', 'end')
        self.config_text.insert('1.0', json.dumps(self.config, indent=2))
        messagebox.showinfo('Reloaded', 'Configuration reloaded')

    def download_logs(self):
        path = filedialog.asksaveasfilename(defaultextension='.json', filetypes=[('JSON', '*.json')])
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self.logs, f, indent=2)
            messagebox.showinfo('Saved', f'Logs saved to {path}')

    def toggle_watcher(self):
        if self.watching:
            self.stop_watcher()
        else:
            self.start_watcher()

    def start_watcher(self):
        folder = self.cfg_watch_var.get() or self.config.get('watch_folder')
        if not folder or not os.path.isdir(folder):
            messagebox.showerror('Error', 'Please select a valid watch folder')
            return
        self.config['watch_folder'] = folder
        # also persist drive root from form
        self.config['drive_root_folder_id'] = self.cfg_drive_root_var.get()
        self.save_config()

        event_handler = NewFileHandler(self.on_new_file_detected)
        self.observer = Observer()
        self.observer.schedule(event_handler, folder, recursive=False)
        self.observer.start()
        self.watching = True
        self.start_btn.config(text='Stop Watcher')
        self.log('WATCHER_STARTED', {'folder': folder})

    def stop_watcher(self):
        if self.observer:
            self.observer.stop()
            self.observer.join()
            self.observer = None
        self.watching = False
        self.start_btn.config(text='Start Watcher')
        self.log('WATCHER_STOPPED', {})

    def on_new_file_detected(self, path):
        # Called from watchdog thread
        now = time.time()

        if path in self.recent_files:
            if now - self.recent_files[path] < 15:
                print("DUPLICATE EVENT IGNORED:", path)
                return

        self.recent_files[path] = now
        
        self.selected_file = path
        self.log('FILE_DETECTED', {'path': path})
        try:
            self.play_newfile_sound()
        except Exception:
            pass
        if self.config.get('auto_open_overlay', True):
            self.root.after(50, lambda: self.show_overlay(path))

    def show_overlay(self, file_path):
        # Overlay that stays on top
        top = tk.Toplevel(self.root)
        top.title('Upload file')
        top.attributes('-topmost', True)
        top.grab_set()
        top.geometry('420x360')

        ttk.Label(top, text=f'File: {os.path.basename(file_path)}').pack(pady=6)

        # Options
        batch_opts = list(
            self.config.get("batch_codes", {}).keys()
        )
        grade_opts = ["11", "12"]
        subject_opts = self.config.get(
            "subjects",
            [
                "Maths",
                "Physics",
                "Chemistry",
                "English",
                "Sanskrit",
                "Botany",
                "Zoology",
                "Biology"
            ]
        )
        course_opts = self.config.get(
            "courses",
            [
                "JEE",
                "NEET"
            ]
        )
        last = self.config.get(
            "last_selection",
            {}
        )
        saved_course = last.get("course", "")
        saved_grade = last.get("grade", "")
        saved_batch = last.get("batch", "")
        saved_subject = last.get("subject", "")

        frm = ttk.Frame(top)
        frm.pack(pady=6, padx=10, fill='x')

        ttk.Label(frm, text='Course').grid(row=0, column=0, sticky='w')
        course_var = tk.StringVar(
            value=last.get(
                "course",
                course_opts[0]
            )
        )
        course_menu = ttk.OptionMenu(frm, course_var, course_opts[0], *course_opts)

        course_menu.grid(row=0, column=1, sticky='ew')

        ttk.Label(frm, text='Grade').grid(row=1, column=0, sticky='w')
        grade_var = tk.StringVar(
            value=last.get(
                "grade",
                grade_opts[0]
            )
        )
        grade_menu = ttk.OptionMenu(frm, grade_var, grade_opts[0], *grade_opts)
        grade_menu.grid(row=1, column=1, sticky='ew')
        
        ttk.Label(frm, text='Batch').grid(row=2, column=0, sticky='w')
        batch_var = tk.StringVar(
            value=last.get(
                "batch",
                batch_opts[0] if batch_opts else ""
            )
        )
        batch_menu = ttk.OptionMenu(frm, batch_var, batch_opts[0], *batch_opts)
        batch_menu.grid(row=2, column=1, sticky='ew')


        ttk.Label(frm, text='Subject').grid(row=3, column=0, sticky='w')
        subject_var = tk.StringVar(
            value=last.get(
                "subject",
                subject_opts[0] if subject_opts else ""
            )
        )
        subject_menu = ttk.OptionMenu(frm, subject_var, subject_opts[0], *subject_opts)
        subject_menu.grid(row=3, column=1, sticky='ew')

        def update_grade_options(*args):
            course = course_var.get()
            grade = grade_var.get()

            rules = self.config.get("course_rules", {})

            grade_data = (
                rules
                .get(course, {})
                .get(grade, {})
            )

            batches = grade_data.get("batches", [])
            subjects = grade_data.get("subjects", [])

            # Batch menu
            if saved_batch in batches:
                batch_var.set(saved_batch)
            elif batches:
                batch_var.set(batches[0])
            else:
                batch_var.set("")

            batch_menu["menu"].delete(0, "end") 

            for item in batches:
                batch_menu["menu"].add_command(
                    label=item,
                    command=lambda v=item: batch_var.set(v)
                )

            # Subject menu
            if saved_subject in subjects:
                subject_var.set(saved_subject)
            elif subjects:
                subject_var.set(subjects[0])
            else:
                subject_var.set("")
            subject_menu["menu"].delete(0, "end")

            for item in subjects:
                subject_menu["menu"].add_command(
                    label=item,
                    command=lambda v=item: subject_var.set(v)
                )


        def update_course_rules(*args):
            course = course_var.get()

            rules = self.config.get("course_rules", {})

            grades = list(
                rules.get(course, {}).keys()
            )

            if saved_grade in grades:
                grade_var.set(saved_grade)
            elif grades:
                grade_var.set(grades[0])
            else:
                grade_var.set("")

            grade_menu["menu"].delete(0, "end")

            for item in grades:
                grade_menu["menu"].add_command(
                    label=item,
                    command=lambda v=item: grade_var.set(v)
                )

            update_grade_options()
        course_var.trace_add(
                "write",
                update_course_rules
            )

        grade_var.trace_add(
                "write",
                update_grade_options
            )
        
        if saved_course in course_opts:
            course_var.set(saved_course)

        print("LAST:", last)
        print(
            course_var.get(),
            grade_var.get(),
            batch_var.get(),
            subject_var.get()
        )


        update_course_rules()
            
        for i in range(2):
            frm.grid_columnconfigure(i, weight=1)

        ttk.Button(top, text='Upload', command=lambda: self.start_upload_thread(file_path, batch_var.get(), grade_var.get(), subject_var.get(), course_var.get(), top)).pack(pady=10)
        ttk.Button(top, text='Cancel', command=lambda: top.destroy()).pack()

    def start_upload_thread(self, path, batch, grade, subject, course, window):

        self.config["last_selection"] = {
            "course": course,
            "grade": grade,
            "batch": batch,
            "subject": subject
        }

        self.save_config()
        
        window.destroy()
        t = threading.Thread(target=self.upload_process, args=(path, batch, grade, subject, course), daemon=True)
        t.start()

    def ensure_drive_service(self):
        if self.drive_service:
            return self.drive_service

        creds = None
        token_path = os.path.join(ROOT, "token.json")
        credentials_path = os.path.join(ROOT, "credentials.json")

        try:
            # Load existing token
            if os.path.exists(token_path):
                creds = Credentials.from_authorized_user_file(
                    token_path,
                    SCOPES
                )

            # Login if needed
            if not creds or not creds.valid:

                if creds and creds.expired and creds.refresh_token:
                    creds.refresh(Request())

                else:
                    flow = InstalledAppFlow.from_client_secrets_file(
                        credentials_path,
                        SCOPES
                    )

                    creds = flow.run_local_server(
                        port=0
                    )

                with open(token_path, "w") as token:
                    token.write(
                        creds.to_json()
                    )

            self.drive_service = build(
                "drive",
                "v3",
                credentials=creds
            )

            self.log(
                "DRIVE_AUTH_OK",
                {"mode": "oauth"}
            )

            return self.drive_service

        except Exception as e:
            self.log(
                "DRIVE_AUTH_FAILED",
                {"error": str(e)}
            )

            messagebox.showerror(
                "Drive auth failed",
                str(e)
            )

            raise

    def find_or_create_folder(self, name, parent_id=None):
        service = self.ensure_drive_service()

        q = f"mimeType='application/vnd.google-apps.folder' and name='{name.replace("'","\\'")}'"
        if parent_id:
            q += f" and '{parent_id}' in parents"
        res = service.files().list(q=q, spaces='drive', fields='files(id,name)', pageSize=5).execute()
        files = res.get('files', [])
        if files:
            return files[0]['id']
        # create
        meta = {'name': name, 'mimeType': 'application/vnd.google-apps.folder'}
        if parent_id:
            meta['parents'] = [parent_id]
        f = service.files().create(body=meta, fields='id').execute()
        self.log('FOLDER_CREATED', {'name': name, 'id': f.get('id')})
        return f.get('id')

    def upload_process(self, path, batch, grade, subject, course):
        try:
            service = self.ensure_drive_service()
        except Exception as e:
            self.log('UPLOAD_ABORTED_AUTH', {'error': str(e)})
            self._beep_for_error()
            return

        # Build folder path: Kothapet / course / class / batchcode / Month Year / subject / Date
        try:
            parent = self.config.get('drive_root_folder_id') or None
            parent = self.find_or_create_folder('Kothapet', parent)
            parent = self.find_or_create_folder(course, parent)
            parent = self.find_or_create_folder(grade, parent)
            # batch code from config
            batch_codes = self.config.get('batch_codes', {})
            batch_code = batch_codes.get(batch, batch)
            parent = self.find_or_create_folder(batch_code, parent)
            month_year = datetime.now().strftime('%B %Y')
            parent = self.find_or_create_folder(month_year, parent)
            parent = self.find_or_create_folder(subject, parent)
            date_str = datetime.now().strftime('%Y-%m-%d')
            parent = self.find_or_create_folder(date_str, parent)

            file_metadata = {'name': os.path.basename(path), 'parents': [parent]}
            media = MediaFileUpload(path, resumable=False)

            info = service.files().get(
                fileId=parent,
                fields="id,name,owners,driveId"
            ).execute()

            
            uploaded = service.files().create(body=file_metadata, media_body=media, fields='id').execute()
            self.log('FILE_UPLOADED', {'path': path, 'fileId': uploaded.get('id')})
            try:
                self.play_success_sound()
            except Exception:
                pass
        except Exception as e:
            import traceback
            traceback.print_exc()

            self.log('UPLOAD_ERROR', {'path': path, 'error': str(e)})
            try:
                self.play_error_sound()
            except Exception:
                pass
            # persist failed upload entry
            try:
                if not hasattr(self, 'failed'):
                    self.failed = []
                # check for existing entry for same path
                existing = None
                for ent in self.failed:
                    if ent.get('path') == path:
                        existing = ent
                        break
                now_iso = datetime.now(UTC).isoformat()
                if existing:
                    # update existing entry
                    existing['batch'] = batch
                    existing['grade'] = grade
                    existing['subject'] = subject
                    existing['course'] = course
                    existing['last_error'] = str(e)
                    existing['last_failed_at'] = now_iso
                    existing['retries'] = existing.get('retries', 1) + 1
                else:
                    self.failed.append({
                        'path': path,
                        'batch': batch,
                        'grade': grade,
                        'subject': subject,
                        'course': course,
                        'error': str(e),
                        'last_failed_at': now_iso,
                        'retries': 1
                    })
                self.save_failed()
                # update UI listbox if present
                try:
                    self.load_failed_into_listbox()
                except Exception:
                    pass
            except Exception:
                pass
            self._beep_for_error()

    def _beep_for_error(self):
        # beep on Windows for 5 seconds
        def beep():
            end = time.time() + 5
            while time.time() < end:
                try:
                    winsound.Beep(750, 400)
                except Exception:
                    try:
                        winsound.MessageBeep()
                    except Exception:
                        pass
                time.sleep(0.1)
        t = threading.Thread(target=beep, daemon=True)
        t.start()


class NewFileHandler(FileSystemEventHandler):
    def can_access_file(self, path):
        try:
            with open(path, "rb"):
                return True
        except Exception:
            return False

    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def wait_for_file_stable(self, path, timeout_seconds=600):
        start_time = time.time()

        while True:
            if not os.path.exists(path):
                if time.time() - start_time > timeout_seconds:
                    return False

                time.sleep(2)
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

            time.sleep(2)

    def on_created(self, event):
        if event.is_directory:
            return

        path = event.src_path

        print("EVENT DETECTED:", path)

        stable = self.wait_for_file_stable(path)

        if not stable:
            print(f"[WARNING] File did not become stable: {path}")
            return
        self.callback(path)

def main():
    root = tk.Tk()
    app = App(root)
    root.protocol('WM_DELETE_WINDOW', lambda: (app.stop_watcher(), root.destroy()))
    root.mainloop()


if __name__ == '__main__':
    main()
