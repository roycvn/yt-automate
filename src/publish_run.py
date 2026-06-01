"""Auto-publish driver for TheStoryBoardz — produces N fresh videos per language
and uploads them all to the single TheStoryBoardz channel.

What it does each run (cron entrypoint):
  for each target language (Hindi, Telugu):
    for i in 1..PER_LANG:
      generate an original SEO-optimized script (via the `claude` CLI),
      render image-mode video + voice + captions + thumbnail,
      upload to TheStoryBoardz (private by default, ready for review).

Both languages target ONE YouTube channel (TheStoryBoardz), so they share one
OAuth refresh token. Resolution order for that token:
    YOUTUBE_REFRESH_TOKEN            (explicit single-channel token)
    YOUTUBE_REFRESH_TOKEN_HINDI      (the token minted for TheStoryBoardz)

Env (see .env.example): ANTHROPIC_API_KEY (fallback only — CLI preferred),
    REPLICATE_API_TOKEN, SARVAM_API_KEY, KLIPR_API_KEY, NEXT_PUBLIC_SUPABASE_URL,
    SUPABASE_SERVICE_ROLE_KEY, YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET,
    YOUTUBE_REFRESH_TOKEN(_HINDI).

Tunables (env, with config/CLI defaults):
    YTA_LANGS=hi,te         languages to publish this run
    YTA_PER_LANG=1          videos per language per run
    YTA_PRIVACY=private     private | unlisted | public
    YTA_USE_CLI=1           1 = generate scripts via the claude CLI

YouTube quota note: videos.insert costs ~1600 units; the default project quota
is 10,000/day => ~6 uploads/day TOTAL across all languages on one GCP project.
Keep YTA_PER_LANG * len(YTA_LANGS) <= 6, or request a quota increase.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from .config import load_config
from .clients.youtube import YouTubeClient
from .produce import produce

ROOT = Path(__file__).resolve().parent.parent
QUOTA_UPLOADS_PER_DAY = 6  # ~10k units / 1600 per insert on a default project


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(name, "")
    items = [x.strip() for x in raw.split(",") if x.strip()]
    return items or default


def resolve_channel_client() -> YouTubeClient | None:
    """One YouTubeClient for TheStoryBoardz, shared by every language."""
    cid = os.environ.get("YOUTUBE_CLIENT_ID")
    sec = os.environ.get("YOUTUBE_CLIENT_SECRET")
    tok = os.environ.get("YOUTUBE_REFRESH_TOKEN") or os.environ.get(
        "YOUTUBE_REFRESH_TOKEN_HINDI"
    )
    if not (cid and sec and tok):
        return None
    return YouTubeClient(cid, sec, tok)


def profile_for_language(cfg: dict, lang: str) -> dict:
    """Pick the channel profile whose language matches `lang`.

    Falls back to cfg["channel"] with the language overridden so a missing
    profile still produces something coherent for that language.
    """
    for prof in (cfg.get("profiles") or {}).values():
        if prof.get("language") == lang:
            return prof
    base = dict(cfg.get("channel", {}))
    base["language"] = lang
    return base


def run() -> dict:
    cfg = load_config()
    langs = _env_list("YTA_LANGS", [str(x) for x in cfg.get("languages", ["hi", "te"])])
    per_lang = int(os.environ.get("YTA_PER_LANG", "1"))
    privacy = os.environ.get("YTA_PRIVACY", cfg.get("publish", {}).get("initial_privacy", "private"))
    use_cli = os.environ.get("YTA_USE_CLI", "1") not in ("0", "false", "False", "")

    total = per_lang * len(langs)
    if total > QUOTA_UPLOADS_PER_DAY and privacy != "private":
        # private uploads to publishAt later still cost the same insert quota,
        # so warn regardless — but only block-warn loudly for public bursts.
        print(f"  WARNING: {total} uploads requested; default YouTube quota allows "
              f"~{QUOTA_UPLOADS_PER_DAY}/day per project. Some may 403 (quotaExceeded).")

    yt = resolve_channel_client()
    if yt is None:
        print("  No TheStoryBoardz channel creds — set YOUTUBE_CLIENT_ID/SECRET + "
              "YOUTUBE_REFRESH_TOKEN(_HINDI). Producing without upload.")

    results: list[dict] = []
    for lang in langs:
        profile = profile_for_language(cfg, lang)
        for i in range(per_lang):
            label = f"{lang} #{i + 1}/{per_lang}"
            print(f"\n=== Producing {label} for {profile.get('name', 'TheStoryBoardz')} ===")
            try:
                res = produce(
                    privacy=privacy,
                    upload=yt is not None,
                    profile=profile,
                    use_cli=use_cli,
                    yt_client=yt,
                )
                res["language"] = lang
                results.append(res)
            except Exception as e:  # one failure shouldn't abort the whole run
                print(f"  {label} FAILED: {e}")
                results.append({"language": lang, "error": str(e)[:500]})

    out_dir = ROOT / "artifacts"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"publish-{int(time.time())}.json"
    payload = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "langs": langs,
        "per_lang": per_lang,
        "privacy": privacy,
        "use_cli": use_cli,
        "results": results,
    }
    out_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"\nDone. {len(results)} item(s). Wrote {out_file}")
    return payload


if __name__ == "__main__":
    run()
