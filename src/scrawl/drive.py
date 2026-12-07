from pathlib import Path
import io

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

from scrawl.config import (
    DRIVE_SCOPES,
    GOOGLE_CREDENTIALS_PATH,
    GOOGLE_TOKEN_PATH,
    GOODNOTES_FOLDER_NAME,
    GOODNOTES_SUBFOLDER_IDS,
)


def get_credentials() -> Credentials:
    creds = None
    if GOOGLE_TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(GOOGLE_TOKEN_PATH), DRIVE_SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(GOOGLE_CREDENTIALS_PATH), DRIVE_SCOPES)
            creds = flow.run_local_server(port=0)
        GOOGLE_TOKEN_PATH.write_text(creds.to_json())
    return creds


def get_drive_service():
    return build("drive", "v3", credentials=get_credentials())


def find_goodnotes_folder(service) -> str | None:
    query = (
        f"name = '{GOODNOTES_FOLDER_NAME}' "
        "and mimeType = 'application/vnd.google-apps.folder' "
        "and trashed = false"
    )
    results = service.files().list(q=query, fields="files(id, name)").execute()
    files = results.get("files", [])
    if not files:
        return None
    return files[0]["id"]


def list_pdfs(service, folder_id: str) -> list[dict]:
    pdfs = []
    page_token = None
    while True:
        query = (
            f"'{folder_id}' in parents "
            "and mimeType = 'application/pdf' "
            "and trashed = false"
        )
        results = (
            service.files()
            .list(
                q=query,
                fields="nextPageToken, files(id, name, modifiedTime)",
                pageToken=page_token,
            )
            .execute()
        )
        pdfs.extend(results.get("files", []))
        page_token = results.get("nextPageToken")
        if not page_token:
            break
    return pdfs


def list_subfolders(service, folder_id: str) -> list[dict]:
    results = (
        service.files()
        .list(
            q=f"'{folder_id}' in parents and mimeType = 'application/vnd.google-apps.folder' and trashed = false",
            fields="files(id, name)",
        )
        .execute()
    )
    return results.get("files", [])


def list_pdfs_recursive(service, folder_id: str, path_prefix: str = "") -> list[dict]:
    pdfs = list_pdfs(service, folder_id)
    for pdf in pdfs:
        pdf["folder_path"] = path_prefix
    for subfolder in list_subfolders(service, folder_id):
        child_path = f"{path_prefix}/{subfolder['name']}" if path_prefix else subfolder["name"]
        pdfs.extend(list_pdfs_recursive(service, subfolder["id"], child_path))
    return pdfs


def get_target_folders(service, root_folder_id: str) -> list[dict]:
    if GOODNOTES_SUBFOLDER_IDS:
        folders = []
        for fid in GOODNOTES_SUBFOLDER_IDS:
            meta = service.files().get(fileId=fid, fields="id, name").execute()
            folders.append(meta)
        return folders
    return [{"id": root_folder_id, "name": GOODNOTES_FOLDER_NAME}]


def download_pdf(service, file_id: str, dest: Path) -> Path:
    request = service.files().get_media(fileId=file_id)
    buf = io.BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    dest.write_bytes(buf.getvalue())
    return dest
