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
from .generate.shorts import make_short, short_metadata, short_windows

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
    # Prefer the broad-scope MANAGE token (TheStoryBoardz) — it can upload AND
    # outlived the upload-only tokens, which Google revoked. Use the matching
    # scope so the refresh doesn't 403 with invalid_scope.
    manage = os.environ.get("YOUTUBE_REFRESH_TOKEN_MANAGE")
    if cid and sec and manage:
        return YouTubeClient(cid, sec, manage,
                             scope="https://www.googleapis.com/auth/youtube")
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


def make_and_upload_shorts(res: dict, lang: str, privacy: str,
                           yt: YouTubeClient | None, n: int = 2) -> list[dict]:
    """Cut N vertical Shorts from a produced long video (distinct windows:
    hook / middle / climax) with a punchy top hook, and upload each.

    Reuses the already-rendered master (no extra image/TTS spend). Returns one
    result dict per Short; never raises (a Short failure must not abort the run).
    """
    final = res.get("final")
    if not final or not Path(final).exists():
        return [{"language": lang, "kind": "short", "error": "no final video to clip"}]
    short_dir = Path(res["work"]) / "short"
    uncap = res.get("uncaptioned")
    ass_path = res.get("ass_path")
    ass_text = (Path(ass_path).read_text(encoding="utf-8")
                if ass_path and Path(ass_path).exists() else None)
    uncap_path = Path(uncap) if uncap and Path(uncap).exists() else None
    hook = res.get("hook", "")
    meta = short_metadata(res)

    src_for_dur = uncap_path or Path(final)
    starts = short_windows(_short_duration(src_for_dur), n)

    results: list[dict] = []
    for i, start_s in enumerate(starts, 1):
        out = {"language": lang, "kind": "short", "parent": res.get("work"),
               "part": i, "start_s": start_s}
        try:
            short = make_short(Path(final), short_dir, start_s=start_s,
                               uncaptioned=uncap_path, ass_text=ass_text,
                               hook_text=hook, name=f"short_{i}")
            # Distinct titles so multiple Shorts from one video aren't dupes.
            title = meta["title"] if len(starts) == 1 else \
                f"{meta['title'][:80].rstrip()} ({i})"
            out["title"] = title
            if yt is None:
                out["youtube"] = "skipped: no channel creds"
                results.append(out); continue
            vid = yt.upload_from_file(short, title, meta["description"],
                                      tags=meta["tags"], privacy=privacy, language=lang)
            out["youtube"] = {"video_id": vid, "url": f"https://youtu.be/{vid}"}
            print(f"  short {i}/{len(starts)} uploaded: {out['youtube']['url']}")
        except Exception as e:  # noqa: BLE001
            out["error"] = str(e)[:500]
            print(f"  short {i}/{len(starts)} FAILED: {e}")
        results.append(out)
    return results


def _short_duration(p: Path) -> float:
    import subprocess
    try:
        return float(subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip())
    except Exception:
        return 0.0


def run() -> dict:
    cfg = load_config()
    langs = _env_list("YTA_LANGS", [str(x) for x in cfg.get("languages", ["hi", "te"])])
    per_lang = int(os.environ.get("YTA_PER_LANG", "1"))
    privacy = os.environ.get("YTA_PRIVACY", cfg.get("publish", {}).get("initial_privacy", "private"))
    use_cli = os.environ.get("YTA_USE_CLI", "1") not in ("0", "false", "False", "")
    shorts = os.environ.get("YTA_SHORTS", "1") not in ("0", "false", "False", "")
    # Shorts cut per long video (each its own videos.insert ~1600 units). With 2
    # languages, 2/long keeps the day at the ~6-upload quota cap (2 long + 4 short).
    shorts_per_long = int(os.environ.get("YTA_SHORTS_PER_LONG", "2")) if shorts else 0

    total = per_lang * len(langs) * (1 + shorts_per_long)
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
                res["kind"] = "long"
                results.append(res)
                # Spin N Shorts out of the freshly-rendered long master.
                if shorts_per_long > 0:
                    print(f"=== Cutting {shorts_per_long} Short(s) for {label} ===")
                    results.extend(make_and_upload_shorts(
                        res, lang, privacy, yt, n=shorts_per_long))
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
        "shorts": shorts,
        "privacy": privacy,
        "use_cli": use_cli,
        "results": results,
    }
    out_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"\nDone. {len(results)} item(s). Wrote {out_file}")
    return payload


if __name__ == "__main__":
    run()
