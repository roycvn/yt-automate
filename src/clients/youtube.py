"""YouTube Data API v3 wrapper — resumable upload from a signed video URL.

Auth: OAuth2 refresh token per channel (one channel per language). Build the
refresh token once via the consent flow with scope
https://www.googleapis.com/auth/youtube.upload (see scripts/youtube_auth.py).

Quota (PLAN.md §7): videos.insert ~1600 units; default ~10k/day => ~6
uploads/day per GCP project. Pace via the cron / request a quota increase.
"""
from __future__ import annotations

import tempfile
from datetime import datetime
from pathlib import Path
from typing import Literal

import httpx

UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"


class YouTubeClient:
    UPLOAD_COST = 1600

    def __init__(self, client_id: str, client_secret: str, refresh_token: str,
                 scope: str = UPLOAD_SCOPE):
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        # The scope the refresh token was granted — re-requested at refresh, so
        # it must match (a broad-scope token 403s if asked for upload-only here).
        self.scope = scope

    def _service(self, scopes: list[str] | None = None):
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        # The scope passed here is re-requested at token refresh, so it must
        # match what the refresh token was actually granted — passing a scope
        # the token doesn't hold yields 'invalid_scope'. Default = upload-only.
        creds = Credentials(
            token=None,
            refresh_token=self.refresh_token,
            client_id=self.client_id,
            client_secret=self.client_secret,
            token_uri="https://oauth2.googleapis.com/token",
            scopes=scopes or [self.scope],
        )
        return build("youtube", "v3", credentials=creds, cache_discovery=False)

    def update_channel_branding(self, *, description: str | None = None,
                                keywords: str | None = None,
                                country: str | None = None,
                                default_language: str | None = None) -> dict:
        """Update the channel's About description + hidden keywords + country.

        NOTE: needs an OAuth token minted with the broader
        'https://www.googleapis.com/auth/youtube' scope (the upload-only token
        will 403). Re-run scripts/youtube_auth.py with that scope to enable.
        """
        svc = self._service(scopes=["https://www.googleapis.com/auth/youtube"])
        mine = svc.channels().list(part="id,brandingSettings", mine=True).execute()
        ch = mine["items"][0]
        cid = ch["id"]
        bs = ch.get("brandingSettings", {})
        chan = bs.setdefault("channel", {})
        if description is not None:
            chan["description"] = description[:1000]
        if keywords is not None:
            chan["keywords"] = keywords           # space-separated; quote phrases
        if country is not None:
            chan["country"] = country
        if default_language is not None:
            chan["defaultLanguage"] = default_language
        return svc.channels().update(
            part="brandingSettings",
            body={"id": cid, "brandingSettings": bs}).execute()

    def set_thumbnail(self, video_id: str, image_path) -> None:
        from googleapiclient.http import MediaFileUpload
        media = MediaFileUpload(str(image_path), mimetype="image/png")
        self._service().thumbnails().set(videoId=video_id, media_body=media).execute()

    def upload_from_file(self, path, title: str, description: str = "",
                         tags: list[str] | None = None,
                         privacy: Literal["private", "unlisted", "public"] = "private",
                         publish_at: datetime | None = None,
                         language: str | None = None,
                         made_for_kids: bool = False) -> str:
        """Upload a local video file. Returns the YouTube video id."""
        from googleapiclient.http import MediaFileUpload

        status: dict = {"privacyStatus": privacy, "selfDeclaredMadeForKids": made_for_kids}
        if publish_at is not None:
            status["privacyStatus"] = "private"
            status["publishAt"] = publish_at.isoformat()
        snippet: dict = {"title": title[:100], "description": description[:5000],
                         "tags": (tags or [])[:30]}
        if language:
            snippet["defaultAudioLanguage"] = language
            snippet["defaultLanguage"] = language

        media = MediaFileUpload(str(path), mimetype="video/mp4",
                                chunksize=8 * 1024 * 1024, resumable=True)
        request = self._service().videos().insert(
            part="snippet,status",
            body={"snippet": snippet, "status": status},
            media_body=media,
        )
        response = None
        while response is None:
            _, response = request.next_chunk()
        return response["id"]

    def upload_from_url(self, video_url: str, title: str, description: str = "",
                        tags: list[str] | None = None,
                        privacy: Literal["private", "unlisted", "public"] = "private",
                        publish_at: datetime | None = None,
                        language: str | None = None,
                        made_for_kids: bool = False) -> str:
        """Download a video from `video_url` and upload it. Returns the YouTube video id."""
        from googleapiclient.http import MediaFileUpload

        status: dict = {"privacyStatus": privacy, "selfDeclaredMadeForKids": made_for_kids}
        if publish_at is not None:
            # Scheduling requires privacyStatus=private + an RFC3339 publishAt.
            status["privacyStatus"] = "private"
            status["publishAt"] = publish_at.isoformat()

        snippet: dict = {"title": title[:100], "description": description[:5000],
                         "tags": (tags or [])[:30]}
        if language:
            snippet["defaultAudioLanguage"] = language
            snippet["defaultLanguage"] = language

        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=True) as tmp:
            with httpx.stream("GET", video_url, timeout=300.0, follow_redirects=True) as r:
                r.raise_for_status()
                for chunk in r.iter_bytes():
                    tmp.write(chunk)
            tmp.flush()

            media = MediaFileUpload(tmp.name, mimetype="video/mp4",
                                    chunksize=8 * 1024 * 1024, resumable=True)
            request = self._service().videos().insert(
                part="snippet,status",
                body={"snippet": snippet, "status": status},
                media_body=media,
            )
            response = None
            while response is None:
                _, response = request.next_chunk()
        return response["id"]
