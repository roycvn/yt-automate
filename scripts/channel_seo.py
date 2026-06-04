"""Push TheStoryBoardz channel-level SEO (About description + keywords + country)
to YouTube via the Data API.

Requires a refresh token minted with the broader scope
'https://www.googleapis.com/auth/youtube' — the upload-only token used by the
publish pipeline will 403. Re-mint with:

    YOUTUBE_OAUTH_SCOPE=https://www.googleapis.com/auth/youtube \
        python scripts/youtube_auth.py        # then put token in .env

The canonical copy lives in docs/CHANNEL_SEO.md — keep these in sync.
"""
from __future__ import annotations

import os
from src.clients.youtube import YouTubeClient

DESCRIPTION = (
    "TheStoryBoardz brings you original animated horror stories in Hindi and "
    "Telugu — chudail, bhoot, deyyam aur supernatural kahaniyan jahan ek aam si "
    "cheez ya jagah achanak khaufnaak ban jaati hai, aur ant mein aata hai ek "
    "rongte khade kar dene wala twist.\n\n"
    "हर हफ़्ते नई डरावनी कहानियाँ — रात की सुनसान सड़कें, पुरानी हवेलियाँ, भटकती "
    "रूहें और ऐसे राज़ जो दफ़न रहने चाहिए थे.\n\n"
    "ప్రతి వారం కొత్త భయానక కథలు — దెయ్యం, ఆత్మలు, శాపం, మరియు ఊహించని మలుపులు.\n\n"
    "🔔 Subscribe karein aur bell dabayein. New Hindi & Telugu horror story every week.\n"
    "📩 Business: roy.cvn@gmail.com"
)

KEYWORDS = (
    '"hindi horror stories" "telugu horror stories" "horror stories in hindi" '
    '"chudail ki kahani" "bhootiya kahani" "deyyam kathalu" "telugu horror" '
    '"animated horror" "scary stories hindi" "ghost stories hindi" '
    '"horror cartoon" "supernatural stories" "midnight horror" '
    '"twist ending horror" "rooh ki kahani" "dayan story" thestoryboardz '
    '"hindi kahaniya" "darr ki kahani"'
)


def main() -> None:
    cid = os.environ["YOUTUBE_CLIENT_ID"]
    sec = os.environ["YOUTUBE_CLIENT_SECRET"]
    # Prefer a dedicated broad-scope token so the upload-only pipeline token
    # stays untouched. Falls back to the shared tokens if you reused one.
    tok = (os.environ.get("YOUTUBE_REFRESH_TOKEN_MANAGE")
           or os.environ.get("YOUTUBE_REFRESH_TOKEN")
           or os.environ["YOUTUBE_REFRESH_TOKEN_HINDI"])
    yt = YouTubeClient(cid, sec, tok)
    res = yt.update_channel_branding(
        description=DESCRIPTION, keywords=KEYWORDS, country="IN", default_language="hi")
    print("Updated channel:", res.get("id"))


if __name__ == "__main__":
    main()
