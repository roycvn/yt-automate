"""Pre-flight YouTube token health check for the daily cron.

Exits 0 if the upload token can authenticate, non-zero otherwise. The cron
wrapper runs this BEFORE the expensive render so a dead token (Google expires
testing-app refresh tokens every 7 days) surfaces a loud alert instead of
silently rendering videos that can't upload.
"""
from __future__ import annotations

import os
import sys

from src.clients.youtube import YouTubeClient


def main() -> int:
    cid = os.environ.get("YOUTUBE_CLIENT_ID")
    sec = os.environ.get("YOUTUBE_CLIENT_SECRET")
    tok = (os.environ.get("YOUTUBE_REFRESH_TOKEN_MANAGE")
           or os.environ.get("YOUTUBE_REFRESH_TOKEN")
           or os.environ.get("YOUTUBE_REFRESH_TOKEN_HINDI"))
    if not (cid and sec and tok):
        print("TOKEN CHECK: missing YOUTUBE_CLIENT_ID/SECRET or refresh token")
        return 2
    scope = ("https://www.googleapis.com/auth/youtube"
             if os.environ.get("YOUTUBE_REFRESH_TOKEN_MANAGE") else
             "https://www.googleapis.com/auth/youtube.upload")
    try:
        yt = YouTubeClient(cid, sec, tok, scope=scope)
        if scope.endswith("youtube"):
            ch = yt._service().channels().list(part="snippet", mine=True).execute()
            title = ch["items"][0]["snippet"]["title"]
        else:
            # upload-only scope can't read channels; just force a token refresh.
            yt._service()._http.credentials.refresh(__import__("google.auth.transport.requests",
                fromlist=["Request"]).Request())
            title = "(upload-scope token refreshed)"
        print(f"TOKEN CHECK: OK -> {title}")
        return 0
    except Exception as e:  # noqa: BLE001
        print(f"TOKEN CHECK: FAILED -> {str(e)[:200]}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
