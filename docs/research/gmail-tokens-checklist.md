# Gmail tokens spike: Google setup checklist

Draft for the S7 OAuth checklist. Console wording drifts; where a label differs, follow the intent. Done from a fresh Google account, in order. Takes about 15 minutes.

Goal: a **Web application** OAuth client, consent screen **External** and **In production** (unverified), scopes `gmail.readonly` and `calendar.readonly` only.

## 1. Create the project

1. Open <https://console.cloud.google.com/> signed in as the account whose inbox and Calendar you will test.
2. Accept the terms if asked.
3. Project picker (top bar), New project. Name it `pooka-spike`. No organization. Create, then select it.

## 2. Enable the two APIs

1. Menu, APIs & Services, Library.
2. Search "Gmail API", open it, Enable.
3. Back to Library, search "Google Calendar API", open it, Enable.

## 3. Configure the consent screen (Google Auth Platform)

1. Menu, APIs & Services, OAuth consent screen (opens Google Auth Platform). Get started.
2. App information: app name `pooka-spike`, user support email = your account.
3. Audience: **External**.
4. Contact information: your email. Agree to the policy, Create.

## 4. Add the scopes

1. Google Auth Platform, Data Access, Add or remove scopes.
2. Select `.../auth/gmail.readonly` and `.../auth/calendar.readonly`. If they are not listed, paste them into "Manually add scopes":
   - `https://www.googleapis.com/auth/gmail.readonly`
   - `https://www.googleapis.com/auth/calendar.readonly`
3. Update, then Save. Add nothing else. Both scopes show as "restricted" or "sensitive"; that is expected for an unverified app.

## 5. Publish to production (do not verify)

Publish app stays disabled until Branding has an app name, support email, **homepage URL and privacy policy URL** (checked 2026-12-18). Each URL's domain must also be an authorized domain.

1. Google Auth Platform, Branding. Application home page and Application privacy policy link: any public pages you control (the spike used the public repo on github.com). Authorized domains: Add domain, enter that domain (github.com was accepted). Save.
2. Google Auth Platform, Audience.
3. Publishing status shows "Testing". Click Publish app, confirm.
4. Status must read **In production**. Do NOT submit for verification. In "Testing" Google expires refresh tokens after 7 days, which would make the spike meaningless.
5. Expect a "needs verification" notice and a user cap (100 users). Ignore both.

## 6. Create the OAuth client

1. Google Auth Platform, Clients, Create client.
2. Application type: **Web application** (not Desktop). Name `pooka-spike-web`.
3. Authorized redirect URIs, Add URI: `http://localhost:8765/` (exact, with trailing slash; Google matches web-client redirects exactly, port included).
4. Leave Authorized JavaScript origins empty. Create.
5. Download JSON from the dialog (Download JSON). The client secret may not be shown again later. Save the file somewhere **outside the repo** (for example `~/Downloads`).

## 7. Authorize

```
uv run spikes/gmail-tokens/authorize.py --client-secret ~/Downloads/client_secret_XXXX.json
```

1. The browser opens Google's consent screen. Pick the same account.
2. "Google hasn't verified this app": click Advanced, then "Go to pooka-spike (unsafe)", then tick both scopes and Continue/Allow.
3. The script prints that the refresh token is in the Keychain and the time to the minute. macOS may ask to allow `security` keychain access; allow it.
4. Delete the downloaded client secret file; the script copied what check needs into the Keychain item.

## 8. Check (day 8 or later)

```
uv run spikes/gmail-tokens/check.py
```

Refreshes from the stored token only, lists one page each of Gmail and Calendar, prints counts, and ends in `PASS` or `FAIL <google error code>`. Exit code 0 only on PASS.

Reading FAIL codes: `invalid_grant` on refresh means the token expired or was revoked (the 7-day failure this spike tests for). `invalid_client` means the client was deleted or the secret changed. `PERMISSION_DENIED` or `accessNotConfigured` means an API from step 2 is not enabled.

## Where things live

- Refresh token, client id and secret: macOS Keychain, service `pooka-spike-gmail-tokens`. Remove with `security delete-generic-password -s pooka-spike-gmail-tokens -a default`.
- Nothing is written into the repo. `.gitignore` also covers `client_secret*.json` and `token*.json` as a backstop.
- Record only dates, times and PASS/FAIL with the error code in findings. Never addresses, subjects or content.

## Notes for S7

- v0 redirects to the tailnet host instead of localhost; register that exact URI on the client. Token lifetime does not depend on the redirect.
- Revoke the spike at <https://myaccount.google.com/permissions> when done.
- Without `access_type=offline` and `prompt=consent` Google may not return a refresh token on a repeat authorization; the script sets both.
