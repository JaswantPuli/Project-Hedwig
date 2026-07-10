"""Google Drive access for Project Hedwig.

Authentication is **OAuth** (installed-app flow) using ``credentials.json`` and a
cached ``token.json`` -- unchanged from the original application.  This module
performs only Drive operations (authenticate, find/create folders, fetch folder
metadata, upload a file); the higher-level orchestration of a single upload
(logging, sounds, failed-upload persistence) lives in ``main.py`` so that this
module stays free of UI and side-channel concerns.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request

import os

from constants import CREDENTIALS_PATH, SCOPES, TOKEN_PATH

LogCallback = Callable[[str, dict[str, Any]], None]


class DriveClient:
    """Authenticates against Google Drive (OAuth) and performs folder/file ops.

    The service handle is created lazily on first use and cached, exactly as the
    original ``ensure_drive_service`` did, so the OAuth browser flow only runs
    when there is no valid cached token.
    """

    def __init__(
        self,
        log: LogCallback,
        on_auth_error: Optional[Callable[[str], None]] = None,
        token_path: str = TOKEN_PATH,
        credentials_path: str = CREDENTIALS_PATH,
    ) -> None:
        self._log = log
        # Optional UI hook so an auth failure can still surface a dialog to the
        # user, preserving the original messagebox behaviour without importing
        # tkinter here.
        self._on_auth_error = on_auth_error
        self._token_path = token_path
        self._credentials_path = credentials_path
        self._service: Optional[Any] = None

    def ensure_service(self) -> Any:
        """Return a cached Drive service, authenticating via OAuth if needed.

        Loads a cached token, refreshes it when expired, or runs the local-server
        OAuth flow for a first-time login, then persists the (possibly renewed)
        token.  Raises on failure after logging ``DRIVE_AUTH_FAILED`` and
        notifying the optional UI error hook -- identical to the original flow.
        """
        if self._service:
            return self._service

        credentials: Optional[Credentials] = None
        try:
            # Load existing token.
            if os.path.exists(self._token_path):
                credentials = Credentials.from_authorized_user_file(
                    self._token_path,
                    SCOPES,
                )

            # Login if needed.
            if not credentials or not credentials.valid:
                if credentials and credentials.expired and credentials.refresh_token:
                    credentials.refresh(Request())
                else:
                    flow = InstalledAppFlow.from_client_secrets_file(
                        self._credentials_path,
                        SCOPES,
                    )
                    credentials = flow.run_local_server(port=0)

                with open(self._token_path, "w") as token_file:
                    token_file.write(credentials.to_json())

            self._service = build("drive", "v3", credentials=credentials)
            self._log("DRIVE_AUTH_OK", {"mode": "oauth"})
            return self._service

        except Exception as error:
            self._log("DRIVE_AUTH_FAILED", {"error": str(error)})
            if self._on_auth_error is not None:
                self._on_auth_error(str(error))
            raise

    def find_or_create_folder(
        self,
        name: str,
        parent_id: Optional[str] = None,
    ) -> Optional[str]:
        """Return the id of the folder ``name`` under ``parent_id``, creating it.

        Searches for an existing folder with the given name (optionally scoped to
        a parent) and returns the first match; otherwise creates the folder and
        logs ``FOLDER_CREATED``.
        """
        service = self.ensure_service()

        # Escape single quotes so they don't terminate the Drive query string.
        # (Computed before the f-string for portability across Python versions.)
        escaped_name = name.replace("'", "\\'")
        query = (
            "mimeType='application/vnd.google-apps.folder' "
            f"and name='{escaped_name}'"
        )
        if parent_id:
            query += f" and '{parent_id}' in parents"

        response = service.files().list(
            q=query,
            spaces="drive",
            fields="files(id,name)",
            pageSize=5,
        ).execute()
        existing = response.get("files", [])
        if existing:
            return existing[0]["id"]

        metadata: dict[str, Any] = {
            "name": name,
            "mimeType": "application/vnd.google-apps.folder",
        }
        if parent_id:
            metadata["parents"] = [parent_id]
        created = service.files().create(body=metadata, fields="id").execute()
        self._log("FOLDER_CREATED", {"name": name, "id": created.get("id")})
        return created.get("id")

    def get_folder_info(self, folder_id: str) -> dict[str, Any]:
        """Fetch metadata for ``folder_id`` (id, name, owners, driveId).

        Preserved from the original upload path: this call validates that the
        destination folder is reachable and will raise if it is not, so it is a
        meaningful pre-upload check rather than dead code.
        """
        service = self.ensure_service()
        return service.files().get(
            fileId=folder_id,
            fields="id,name,owners,driveId",
        ).execute()

    def upload_file(self, path: str, parent_id: str) -> dict[str, Any]:
        """Upload the local file at ``path`` into the folder ``parent_id``."""
        service = self.ensure_service()
        file_metadata = {"name": os.path.basename(path), "parents": [parent_id]}
        media = MediaFileUpload(path, resumable=False)
        return service.files().create(
            body=file_metadata,
            media_body=media,
            fields="id",
        ).execute()
