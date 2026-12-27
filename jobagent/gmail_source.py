"""Fetch alert emails from Gmail using read-only access."""
import base64
import os
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


class LoginExpired(Exception):
    """Google ended the approval; in "Testing" mode this happens every 7 days."""


def login(root: Path) -> Credentials:
    """Ask for approval in the browser and store the result."""
    flow = InstalledAppFlow.from_client_secrets_file(root / "credentials.json", SCOPES)
    return _save(root, flow.run_local_server(port=0))


def _save(root: Path, creds: Credentials) -> Credentials:
    # Create the file readable by its owner only.
    fd = os.open(root / "token.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(creds.to_json())
    return creds


def _credentials(root: Path) -> Credentials:
    token = root / "token.json"
    creds = Credentials.from_authorized_user_file(token, SCOPES) if token.exists() else None
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as e:
            raise LoginExpired from e
        return _save(root, creds)
    return login(root)


def extract_html(payload: dict) -> str:
    """Email bodies are a tree of MIME parts; collect every text/html part."""
    html = ""
    if payload.get("mimeType") == "text/html":
        data = payload.get("body", {}).get("data", "")
        html = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
    return html + "".join(extract_html(p) for p in payload.get("parts", []))


def fetch_emails(root: Path, query: str) -> list[str]:
    messages = build("gmail", "v1", credentials=_credentials(root)).users().messages()
    result = []
    request = messages.list(userId="me", q=query)
    while request is not None:
        response = request.execute()
        for item in response.get("messages", []):
            message = messages.get(userId="me", id=item["id"], format="full").execute()
            result.append(extract_html(message["payload"]))
        request = messages.list_next(request, response)
    return result
