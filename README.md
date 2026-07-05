Lectures Uploader
=================

This is a simple Python/Tkinter app that watches a folder and uploads newly created files to Google Drive using a folder structure.

Features
- Watch a folder for new files
- When a new file is detected, a topmost overlay asks for Batch, Grade, Subject and Course
- Upload the file to Google Drive into folders: Kothapet / Course / Grade / BatchCode / Month Year / Subject / Date
- Configurable `config.json` (batch codes, watch folder, drive root folder id)
- Logs written to `logs.json` and visible in the UI; logs can be downloaded as JSON
- On error, the app beeps for 5 seconds (Windows)

Setup
-----

1) Python

   Install Python 3.8+ on Windows.

2) Create a virtual environment (recommended) and install requirements:

   ```pwsh
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

3) Google Drive API credentials (Service account - recommended for multi-machine deployment)

   - Go to https://console.developers.google.com/ and select your project (or create a new one).
   - In "APIs & Services" > "Library" enable the Google Drive API.
   - In "IAM & Admin" > "Service accounts" create a new service account (name it `lectures-uploader-sa` or similar).
   - After creating the service account, open it, go to "Keys" → "Add Key" → "Create new key" → JSON. Download the JSON key file and save it into the app folder as `service-account.json` (or another filename; set the same name in `config.json` under `service_account_key`).
   - In Google Drive, create or choose the destination folder and share it with the service account email (the email looks like `name@project-id.iam.gserviceaccount.com`) and grant Editor permission. Alternatively set `drive_root_folder_id` to a folder ID that is shared with the service account.

   Notes:
   - Service accounts are non-interactive: the app will use the key file and won't open a browser.
   - Treat the JSON key like a secret; distribute it only to authorized machines and protect filesystem permissions.

4) Configure

   - Open `config.json`. Set `watch_folder` to the folder you want to monitor on that machine.
   - Set `service_account_key` to the filename of the service account JSON key (e.g. `service-account.json`).
   - Edit `batch_codes` to map batch names (AJ1...) to the special code strings you want to use as the folder name on Drive.
   - Optionally set `drive_root_folder_id` to the ID of a folder in your Drive that is shared with the service account. Leave blank to put `Kothapet` in the Drive root of the service account's accessible area.

Usage
-----

Run the app:

```pwsh
python main.py
```

In the UI:
- Home: Start the watcher and pick the folder to watch. When a new file appears, an overlay will appear to enter metadata and upload.
- Config: Edit and save `config.json` from the UI.
- Logs: View recent logs and download the log file as JSON.

Notes & Next steps
- This version uses a service account and is suitable for multi-machine deployment where all clients upload into a shared Drive folder.
- Consider adding:
   - Upload retries and progress UI
   - Better filtering for temporary files
   - More robust error handling and unit tests

If you want, I can:
- Add automatic retries and a queue
- Add tests and linting
- Build an installer for your Windows machines
