"""Refresh the TikTok user access token and export it for the workflow.

Run inside GitHub Actions with TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET and
TIKTOK_REFRESH_TOKEN in the environment. Writes TIKTOK_ACCESS_TOKEN (and the new
refresh token) to $GITHUB_ENV so later steps use them, and never prints secrets.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"


def main() -> int:
    client_key = os.environ.get("TIKTOK_CLIENT_KEY")
    client_secret = os.environ.get("TIKTOK_CLIENT_SECRET")
    refresh_token = os.environ.get("TIKTOK_REFRESH_TOKEN")
    if not (client_key and client_secret and refresh_token):
        print("::warning::TikTok refresh skipped (missing client key/secret or refresh token).")
        return 0

    data = urllib.parse.urlencode({
        "client_key": client_key,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }).encode()

    request = urllib.request.Request(
        TOKEN_URL,
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        print(f"::error::TikTok token refresh failed: HTTP {exc.code}")
        return 1

    access_token = payload.get("access_token")
    if not access_token:
        print(f"::error::TikTok token refresh returned no access_token ({payload.get('error')})")
        return 1

    env_file = os.environ.get("GITHUB_ENV")
    if env_file:
        with open(env_file, "a", encoding="utf-8") as handle:
            handle.write(f"TIKTOK_ACCESS_TOKEN={access_token}\n")
            if payload.get("refresh_token"):
                handle.write(f"TIKTOK_REFRESH_TOKEN={payload['refresh_token']}\n")
            expires_in = payload.get("expires_in")
            if expires_in:
                print(f"TikTok token refreshed (valid ~{int(expires_in) // 3600}h).")
    else:
        print("TikTok token refreshed (no GITHUB_ENV to write to).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
