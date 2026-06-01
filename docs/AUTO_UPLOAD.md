# Auto-upload to TheStoryBoardz (Hindi + Telugu)

Fully automated daily pipeline: generate original SEO-optimized stories in
**Hindi and Telugu**, render them (image-mode → no fal needed), and upload both
to the single **TheStoryBoardz** YouTube channel. Scripts/SEO are generated via
the local **`claude` CLI** (your subscription) with the Anthropic API as a
fallback.

## What runs

`python -m src.publish_run` — the driver:

```
for lang in YTA_LANGS (hi, te):
  for i in 1..YTA_PER_LANG:
    claude CLI → original script + title + description + tags + thumbnail concept
    Replicate Flux → one image per scene  (image mode; no fal video credits)
    Sarvam → narration in the scene language
    Klipr → caption-burn + finishing
    Replicate/Klipr → thumbnail
    YouTube → upload (private) to TheStoryBoardz + set thumbnail
```

Per-item output and a run summary land in `artifacts/publish-<ts>.json`.

## One channel, both languages

TheStoryBoardz hosts Hindi **and** Telugu videos, so a single OAuth refresh
token uploads both. `publish_run` resolves the token as:

1. `YOUTUBE_REFRESH_TOKEN` (explicit single-channel token), else
2. `YOUTUBE_REFRESH_TOKEN_HINDI` (already minted for TheStoryBoardz).

`defaultAudioLanguage` / `defaultLanguage` are still set per video (`hi`/`te`)
so YouTube indexes each correctly.

## Configuration

Tunables (env, with defaults — see `.env.example`):

| Env | Default | Meaning |
| --- | --- | --- |
| `YTA_LANGS` | `hi,te` | Languages to publish each run |
| `YTA_PER_LANG` | `1` | Videos per language per run |
| `YTA_PRIVACY` | `private` | `private` \| `unlisted` \| `public` |
| `YTA_USE_CLI` | `1` | `1` = generate via the `claude` CLI |

Channel voice/niche/art-style per language come from `config.yaml → profiles`
("Hindi Horror — TheStoryBoardz", "Telugu Horror — TheStoryBoardz").

## YouTube API limits (important)

- **Daily quota:** a new GCP project gets **10,000 units/day**.
- **`videos.insert` cost:** **~1,600 units** each → **~6 uploads/day total**
  across *all* languages on one project.
- **`thumbnails.set`:** ~50 units (negligible).
- Keep `YTA_PER_LANG × len(YTA_LANGS) ≤ 6`. The current default (1 Hindi +
  1 Telugu = 2/day) is well within quota with headroom for retries.
- Need more? Request a quota increase in the Google Cloud Console
  (APIs & Services → YouTube Data API v3 → Quotas), or add a second GCP
  project/OAuth client.
- **Upload-default privacy gotcha:** unverified API projects may force new
  uploads to `private` regardless of the requested status until the channel/app
  is reviewed. We upload `private` first anyway, so this is a non-issue.
- **Rate/burst:** resumable uploads are chunked (8 MB) and paced by the cron;
  no special burst handling needed at ≤6/day.

## Cron

`railway.generator.json` runs the driver daily:

```json
"startCommand": "python -m src.publish_run",
"cronSchedule": "30 1 * * *"     // 01:30 UTC ≈ 07:00 IST
```

Adjust the cron expression for your preferred publish time. For a staggered
SEO-friendly cadence you can instead run more often with `YTA_PER_LANG=1` and
switch `YTA_PRIVACY=public` (or schedule via `publish_at`) once you trust the
output.

## First-time setup

1. **Mint the channel token** (once, locally — opens a browser):
   ```bash
   export YOUTUBE_CLIENT_ID=...; export YOUTUBE_CLIENT_SECRET=...
   python scripts/youtube_auth.py        # sign in as TheStoryBoardz
   ```
   Put the printed token in `.env` as `YOUTUBE_REFRESH_TOKEN`
   (or `YOUTUBE_REFRESH_TOKEN_HINDI`). ✅ Already set for Hindi in this repo's
   `.env`; the same token now also drives Telugu.
2. **Confirm the other keys** in `.env`: `REPLICATE_API_TOKEN`, `SARVAM_API_KEY`,
   `KLIPR_API_KEY`, `NEXT_PUBLIC_SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`,
   and either a logged-in `claude` CLI or `ANTHROPIC_API_KEY`.
3. **Dry-run one item locally** (private, reviewable):
   ```bash
   YTA_PER_LANG=1 YTA_LANGS=hi YTA_PRIVACY=private python -m src.publish_run
   ```
   Review it in YouTube Studio, then run both languages:
   ```bash
   YTA_PER_LANG=1 YTA_LANGS=hi,te python -m src.publish_run
   ```
4. **Deploy the cron** (Railway generator service uses `railway.generator.json`).

## Going public

When you're happy with the private outputs, flip visibility:

- Immediate: `YTA_PRIVACY=public`.
- Scheduled (recommended for SEO/cadence): keep uploads private and pass a
  staggered `publish_at` per video — `produce(..., publish_at=<datetime>)`
  already supports it; wire a schedule in `publish_run` (e.g. now + i×8h).

Each upload costs real money (Replicate images + Sarvam voice + Klipr) — the
driver isolates failures per item so one bad render never aborts the run.
