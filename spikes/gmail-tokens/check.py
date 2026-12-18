# /// script
# requires-python = ">=3.11"
# dependencies = ["google-auth>=2.30", "google-api-python-client>=2.130"]
# ///
"""Spike: refresh from the stored refresh token only, list one page of Gmail and Calendar.

Usage:
    uv run spikes/gmail-tokens/check.py

Prints counts only, then exactly one final line: PASS or FAIL <google error code>.
Never prints addresses, subjects, ids or content.
"""

import json
import subprocess
import sys
from datetime import datetime

SERVICE = "pooka-spike-gmail-tokens"
ACCOUNT = "default"


def load_stored() -> dict:
    out = subprocess.run(
        ["security", "find-generic-password", "-s", SERVICE, "-a", ACCOUNT, "-w"],
        capture_output=True,
        text=True,
    )
    if out.returncode != 0:
        print("no stored token in the Keychain; run authorize.py first")
        raise SystemExit("FAIL no_stored_token")
    return json.loads(out.stdout)


def code_of(exc: Exception) -> str:
    """Google's error code only: OAuth 'error' (e.g. invalid_grant) or API status/reason."""
    from google.auth.exceptions import RefreshError
    from googleapiclient.errors import HttpError

    if isinstance(exc, RefreshError):
        body = exc.args[1] if len(exc.args) > 1 and isinstance(exc.args[1], dict) else {}
        return str(body.get("error", "refresh_error")).replace(" ", "_")
    if isinstance(exc, HttpError):
        try:
            err = json.loads(exc.content)["error"]
            return str(err.get("status") or err.get("code") or exc.resp.status).replace(" ", "_")
        except Exception:
            return str(exc.resp.status)
    return type(exc).__name__


def main() -> str:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    print(f"Check at {datetime.now().astimezone():%Y-%m-%d %H:%M %Z}")
    stored = load_stored()
    creds = Credentials(
        token=None,  # force a refresh: access token comes from the refresh token only
        refresh_token=stored["refresh_token"],
        client_id=stored["client_id"],
        client_secret=stored["client_secret"],
        token_uri=stored["token_uri"],
    )
    try:
        creds.refresh(Request())
        print("refresh: ok")
        gmail = build("gmail", "v1", credentials=creds, cache_discovery=False)
        msgs = gmail.users().messages().list(userId="me", maxResults=100).execute()
        print(f"gmail messages on first page: {len(msgs.get('messages', []))}")
        cal = build("calendar", "v3", credentials=creds, cache_discovery=False)
        events = cal.events().list(calendarId="primary", maxResults=250).execute()
        print(f"calendar events on first page: {len(events.get('items', []))}")
    except Exception as exc:  # report Google's code only, never the message body
        return f"FAIL {code_of(exc)}"
    return "PASS"


if __name__ == "__main__":
    try:
        result = main()
    except SystemExit as e:
        result = str(e.code)
    print(result)
    sys.exit(0 if result == "PASS" else 1)
