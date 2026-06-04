"""Derive a vertical YouTube Short (9:16, <=60s) from a finished long video.

A Short is just a regular `videos.insert` upload (same ~1600-unit quota cost as
a long video) that YouTube auto-classifies as a Short because it is vertical and
<=60s with `#Shorts` in the metadata. We cut an engaging window out of the
already-rendered, already-captioned long master — so the Short inherits the same
voice, captions and art with no extra image/TTS spend.

Captions in the master sit bottom-centre, which survives the centre crop to 9:16.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

W, H, FPS = 1080, 1920, 30


def _duration(src: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(src)],
        capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def make_short(final: Path, out_dir: Path, *, start_s: float | None = None,
               length_s: float = 50.0) -> Path:
    """Cut a vertical Short from `final`. Returns the written mp4 path.

    `start_s` defaults to ~8s in (skip the branded intro/title card) so the cut
    opens on the story's hook rather than the channel bumper. The window is
    clamped to the master's real length and capped at 58s (Shorts must be <60s).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "short.mp4"
    total = _duration(final)
    length_s = min(length_s, 58.0)
    if start_s is None:
        start_s = 8.0 if total > 8.0 + length_s else 0.0
    # Don't run past the end of the master.
    if total and start_s + length_s > total:
        start_s = max(0.0, total - length_s)

    # Centre-crop 16:9 -> 9:16, scale to 1080x1920, gentle re-encode. -ss before
    # -i for a fast, keyframe-accurate seek; audio re-encoded to keep A/V synced.
    vf = f"crop=ih*9/16:ih,scale={W}:{H},fps={FPS},format=yuv420p"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-ss", f"{start_s:.2f}", "-t", f"{length_s:.2f}", "-i", str(final),
         "-vf", vf,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)],
        check=True)
    return out


def short_metadata(long_meta: dict) -> dict:
    """Build Short title/description/tags from the long video's metadata.

    Adds the `#Shorts` signal YouTube uses to classify the upload, while keeping
    the same SEO keywords/tags so the Short reinforces the long video's ranking.
    """
    base_title = long_meta.get("title", "").strip()
    # Keep room for the " #Shorts" suffix under YouTube's 100-char title limit.
    title = (base_title[:88].rstrip() + " #Shorts") if base_title else "#Shorts"
    desc = (long_meta.get("description", "").strip()
            + "\n\n#Shorts #YouTubeShorts").strip()
    tags = list(long_meta.get("tags", []))
    for extra in ("shorts", "youtube shorts"):
        if extra not in tags:
            tags.append(extra)
    return {"title": title, "description": desc, "tags": tags}
