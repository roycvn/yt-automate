"""Derive a vertical YouTube Short (9:16, <=60s) from a finished long video.

A Short is just a regular `videos.insert` upload (same ~1600-unit quota cost as
a long video) that YouTube auto-classifies as a Short because it is vertical and
<=60s with `#Shorts` in the metadata.

We cut the window out of the *un-captioned* master and burn a fresh, vertically
fitted caption — cropping the already-captioned 16:9 master would slice the wide
caption lines off at the 9:16 edges. If the un-captioned source/ASS isn't
available we fall back to cropping the captioned `final`.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .finishing import _libass_ffmpeg, FONTS_DIR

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


def _ts_parse(t: str) -> float:
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _ts_fmt(t: float) -> str:
    h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
    return f"{h:d}:{m:02d}:{s:05.2f}"


def _window(total: float, start_s: float | None, length_s: float) -> tuple[float, float]:
    length_s = min(length_s, 58.0)
    if start_s is None:
        start_s = 8.0 if total > 8.0 + length_s else 0.0
    if total and start_s + length_s > total:
        start_s = max(0.0, total - length_s)
    return start_s, length_s


def _vertical_ass(ass_text: str, start_s: float, length_s: float,
                  hook_text: str = "") -> str:
    """Re-target the long video's ASS to a 1080x1920 frame and the cut window.

    - swaps PlayRes to portrait, enlarges the caption + lifts it into the lower
      third, and narrows margins so lines wrap inside 1080px (no edge clipping)
    - keeps only Caption events overlapping [start, start+len], shifted to 0
    - drops the long video's intro/outro Title cards
    - if `hook_text` is set, burns a big punchy hook at the TOP for the first
      ~3s to stop the scroll (the single biggest lever on Shorts retention)
    """
    out: list[str] = []
    for ln in ass_text.split("\n"):
        if ln.startswith("PlayResX:"):
            out.append("PlayResX: 1080"); continue
        if ln.startswith("PlayResY:"):
            out.append("PlayResY: 1920"); continue
        if ln.startswith("Style: Caption,"):
            c = ln.split(",")
            # Format cols: Name,Font,Fontsize,...,MarginL,MarginR,MarginV,Encoding
            c[2] = "84"          # bigger caption for a phone-sized Short
            c[-4] = "60"         # MarginL
            c[-3] = "60"         # MarginR
            c[-2] = "300"        # MarginV — sit in the lower third, clear of edge
            out.append(",".join(c)); continue
        if ln.startswith("Dialogue:"):
            m = re.match(r"(Dialogue:\s*\d+,)([0-9:.]+),([0-9:.]+),([^,]+),(.*)", ln)
            if not m:
                continue
            style = m.group(4).strip()
            if style != "Caption":         # drop intro/outro Title cards
                continue
            s, e = _ts_parse(m.group(2)), _ts_parse(m.group(3))
            if e <= start_s or s >= start_s + length_s:
                continue
            ns = max(0.0, s - start_s)
            ne = min(length_s, e - start_s)
            if ne <= ns:
                continue
            out.append(f"{m.group(1)}{_ts_fmt(ns)},{_ts_fmt(ne)},{m.group(4)},{m.group(5)}")
            continue
        out.append(ln)
    if hook_text:
        # Top-centered (\an8), bold, yellow, heavy outline, gentle pop-in.
        hook = hook_text.replace("\n", " ").replace(",", " ").strip()
        fx = r"{\an8\fs104\b1\c&H0000FFFF&\bord5\shad2\fad(150,250)\t(0,300,\fscx112\fscy112)}"
        out.append(f"Dialogue: 0,0:00:00.00,0:00:03.00,Caption,,0,0,0,,{fx}{hook}")
    return "\n".join(out)


def short_windows(total: float, n: int, length_s: float = 50.0) -> list[float]:
    """Pick `n` non-overlapping start offsets spread across the video — the
    opening hook, the middle build, and the climax — so each Short is a
    different, self-contained moment rather than the same intro clip."""
    n = max(1, n)
    usable = max(total - length_s, 0.0)
    if usable <= 0:
        return [0.0]
    if n == 1:
        return [min(8.0, usable)]
    # Spread starts from ~5% to ~85% of the usable span.
    lo, hi = 0.05 * usable, 0.85 * usable
    step = (hi - lo) / (n - 1)
    return [round(lo + i * step, 2) for i in range(n)]


def make_short(final: Path, out_dir: Path, *, start_s: float | None = None,
               length_s: float = 50.0, uncaptioned: Path | None = None,
               ass_text: str | None = None, hook_text: str = "",
               name: str = "short") -> Path:
    """Cut a vertical Short. Prefers un-captioned source + fresh vertical
    captions (+ a top hook); falls back to cropping the captioned `final`.
    `name` lets the caller write multiple distinct Shorts in one dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{name}.mp4"
    ff = _libass_ffmpeg()

    src = uncaptioned if (uncaptioned and Path(uncaptioned).exists()) else final
    start_s, length_s = _window(_duration(Path(src)), start_s, length_s)
    vf = f"crop=ih*9/16:ih,scale={W}:{H},fps={FPS},format=yuv420p"

    if src is uncaptioned and ass_text:
        # 1) crop the un-captioned window to 9:16, 2) burn a vertical caption.
        raw = out_dir / f"{name}_raw.mp4"
        subprocess.run(
            [ff, "-y", "-loglevel", "error", "-ss", f"{start_s:.2f}",
             "-t", f"{length_s:.2f}", "-i", str(src), "-vf", vf,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-c:a", "aac", "-b:a", "160k", str(raw)], check=True)
        ass_path = out_dir / f"{name}.ass"
        ass_path.write_text(_vertical_ass(ass_text, start_s, length_s, hook_text),
                            encoding="utf-8")
        esc = lambda p: str(p).replace("\\", "\\\\").replace(":", r"\:")
        cap = f"ass=filename='{esc(ass_path)}':fontsdir='{esc(FONTS_DIR)}'"
        subprocess.run(
            [ff, "-y", "-loglevel", "error", "-i", str(raw), "-vf", cap,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart",
             str(out)], check=True)
        return out

    # Fallback: crop the already-captioned master (wide captions may clip).
    subprocess.run(
        [ff, "-y", "-loglevel", "error", "-ss", f"{start_s:.2f}",
         "-t", f"{length_s:.2f}", "-i", str(src), "-vf", vf,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)],
        check=True)
    return out


def short_metadata(long_meta: dict) -> dict:
    """Build Short title/description/tags from the long video's metadata."""
    base_title = long_meta.get("title", "").strip()
    title = (base_title[:88].rstrip() + " #Shorts") if base_title else "#Shorts"
    desc = (long_meta.get("description", "").strip()
            + "\n\n#Shorts #YouTubeShorts").strip()
    tags = list(long_meta.get("tags", []))
    for extra in ("shorts", "youtube shorts"):
        if extra not in tags:
            tags.append(extra)
    return {"title": title, "description": desc, "tags": tags}
