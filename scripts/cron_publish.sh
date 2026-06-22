#!/bin/bash
# Cron entrypoint for TheStoryBoardz auto-publish.
# Generates max 6 videos/day (3 Hindi + 3 Telugu) and uploads to the channel.
# Runs with a minimal cron environment, so PATH and .env are set explicitly.
set -euo pipefail

REPO="/Users/roycvn/Desktop/repos/yta"
cd "$REPO"

# claude CLI, ffmpeg, node all live in /usr/local/bin — cron's PATH won't include it.
export PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

# Load secrets (.env) into the environment.
set -a
. "$REPO/.env"
set +a

# Daily plan: 1 long per language (hi + te) + 1 Short cut from each long.
# => 2 long + 2 Shorts = 4 videos.insert/day, within YouTube's ~6/day quota.
# Long videos target ~20-25 min (config.yaml scenes + script prompt).
export YTA_LANGS="hi,te"
export YTA_PER_LANG="1"
export YTA_SHORTS="1"
# Shorts cut per long video, from distinct windows (hook/middle/climax) with a
# punchy top hook. 2/long keeps the day at the ~6/day quota (2 long + 4 short).
# Shorts are the discovery engine for a new channel — bump to 3 after a quota
# increase, or set YTA_LANGS=hi for a single-language 1 long + 3 short day.
export YTA_SHORTS_PER_LONG="2"
export YTA_PRIVACY="public"
export YTA_USE_CLI="1"

mkdir -p "$REPO/logs"
TS="$(date +%Y%m%d-%H%M%S)"
LOG="$REPO/logs/cron-publish-$TS.log"

echo "=== cron_publish start $TS ===" >>"$LOG"

# Pre-flight: verify the upload token before the expensive render. Google expires
# testing-app refresh tokens every 7 days, so alert loudly instead of rendering
# videos that can't upload. Fix: publish the OAuth app + re-mint the token.
ALERT="$REPO/logs/TOKEN_ALERT.txt"
if ! PYTHONPATH="$REPO" "$REPO/.venv/bin/python" scripts/check_token.py >>"$LOG" 2>&1; then
    msg="[$TS] YouTube token INVALID — uploads will fail. Publish the OAuth app + re-mint YOUTUBE_REFRESH_TOKEN_MANAGE (see docs/AUTO_UPLOAD.md)."
    echo "$msg" | tee "$ALERT" >>"$LOG"
    # Best-effort desktop notification (may be silent under launchd).
    osascript -e 'display notification "YouTube token expired — uploads down. Re-mint the token." with title "TheStoryBoardz cron"' 2>/dev/null || true
    echo "=== cron_publish ABORTED (bad token) $(date +%Y%m%d-%H%M%S) ===" >>"$LOG"
    exit 1
fi
# Token healthy — clear any stale alert.
rm -f "$ALERT" 2>/dev/null || true

"$REPO/.venv/bin/python" -m src.publish_run >>"$LOG" 2>&1
echo "=== cron_publish done $(date +%Y%m%d-%H%M%S) (exit $?) ===" >>"$LOG"
