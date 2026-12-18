# /// script
# requires-python = ">=3.11"
# dependencies = ["google-auth-oauthlib>=1.2"]
# ///
"""Spike: authorize Gmail read + Calendar read and store the refresh token in the macOS Keychain.

Usage:
    uv run spikes/gmail-tokens/authorize.py --client-secret ~/Downloads/client_secret_XXXX.json
    uv run spikes/gmail-tokens/authorize.py --selftest     # keychain round trip with a dummy value

Prints the time to the minute, never the token. The client secret JSON is read once and
copied into the Keychain item along with the refresh token, so you can delete the file after.
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
]
SERVICE = "pooka-spike-gmail-tokens"
ACCOUNT = "default"
PORT = 8765  # the redirect URI registered in the console is http://localhost:8765/


def keychain_write(value: str, service: str = SERVICE) -> None:
    # -U updates an existing item. The value is briefly visible in this process's argv.
    subprocess.run(
        ["security", "add-generic-password", "-U", "-s", service, "-a", ACCOUNT, "-w", value],
        check=True,
        capture_output=True,
    )


def keychain_read(service: str = SERVICE) -> str:
    out = subprocess.run(
        ["security", "find-generic-password", "-s", service, "-a", ACCOUNT, "-w"],
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.rstrip("\n")


def keychain_delete(service: str = SERVICE) -> None:
    subprocess.run(
        ["security", "delete-generic-password", "-s", service, "-a", ACCOUNT],
        check=True,
        capture_output=True,
    )


def selftest() -> int:
    svc = SERVICE + "-selftest"
    keychain_write("dummy-value", svc)
    ok = keychain_read(svc) == "dummy-value"
    keychain_delete(svc)
    print("selftest PASS" if ok else "selftest FAIL")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--client-secret", type=Path, help="client_secret JSON downloaded from the console")
    ap.add_argument("--selftest", action="store_true", help="keychain round trip with a dummy value")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if not args.client_secret:
        ap.error("--client-secret is required")

    path = args.client_secret.expanduser().resolve()
    cfg = json.loads(path.read_text())
    if "web" not in cfg:
        print("FAIL: this is not a Web application client (no 'web' key). Recreate it as type Web application.")
        return 1

    from google_auth_oauthlib.flow import InstalledAppFlow

    print("Expect Google's 'hasn't verified this app' screen: click Advanced, then continue, then Allow.")
    flow = InstalledAppFlow.from_client_config(cfg, SCOPES)
    # Web-server flow: browser to consent screen, redirect caught on localhost.
    # access_type=offline + prompt=consent so Google always returns a refresh token.
    creds = flow.run_local_server(
        host="localhost",
        port=PORT,
        open_browser=True,
        access_type="offline",
        prompt="consent",
        authorization_prompt_message="Opening the browser. If nothing opens, visit: {url}",
        success_message="Authorized. You can close this tab.",
    )
    if not creds.refresh_token:
        print("FAIL: Google returned no refresh token.")
        return 1

    web = cfg["web"]
    keychain_write(
        json.dumps(
            {
                "refresh_token": creds.refresh_token,
                "client_id": web["client_id"],
                "client_secret": web["client_secret"],
                "token_uri": web.get("token_uri", "https://oauth2.googleapis.com/token"),
            }
        )
    )
    print(f"Refresh token stored in the macOS Keychain (service {SERVICE}).")
    print(f"Authorized at {datetime.now().astimezone():%Y-%m-%d %H:%M %Z}")
    print("Run check.py on day 8 or later. You can now delete the client secret file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
