"""Automated script generation via Claude — niche-agnostic.

Driven by a CHANNEL PROFILE (config), so the same engine writes for any
channel: horror, moral stories, cooking, motivation, tech, history, etc. The
model also returns a per-video THUMBNAIL CONCEPT (subject + hook text) chosen
to fit *this* video — so thumbnails are contextual, not a fixed template.

Output is a structured object: title + SEO + ordered scenes (narration +
image prompt) + thumbnail concept.

Env: ANTHROPIC_API_KEY
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict

DEFAULT_MODEL = "claude-haiku-4-5-20251001"   # ~5-10s vs sonnet ~30s

# Channel profile keys (all optional; sensible fallbacks). Set in config.yaml.
DEFAULT_PROFILE = {
    "name": "My Channel",
    "language": "hi",
    "language_name": "Hindi (Devanagari)",
    "niche": "short engaging stories",
    "tone": "engaging, clear, emotionally resonant",
    "audience": "general audience",
    "format": "narrated story with a strong hook and a satisfying payoff",
    "art_style": "cinematic, high quality, consistent style across scenes",
    "scenes": 54,
}

SYSTEM_TEMPLATE = """You are a scriptwriter + creative director for the YouTube
channel "{name}".

CHANNEL PROFILE
- Niche: {niche}
- Tone: {tone}
- Target audience: {audience}
- Video format: {format}
- Narration language: {language_name}

TASK
Write ONE original, 100% new LONG-FORM video for this channel ({scenes} scenes,
**~20-25 minutes** of narration total). Never copy existing works, names, or
plots. Open with a strong hook, sustain interest with rising tension and
mini-cliffhangers, and land a satisfying ending appropriate to the niche.

LANGUAGE: Write each scene's `narration` in fluent, natural **English** — it is
translated to {language_name} afterward for the voiceover, so write it as a
polished English story (this yields cleaner, more grammatical {language_name}
than writing the script directly in {language_name}). BUT the `title`,
`title_translit`, `description`, `tags` and thumbnail `hook` MUST still be in
{language_name} for local SEO.

LENGTH IS CRITICAL — this is a long story, not a short. Each scene's `narration`
must be a SUBSTANTIAL paragraph of **5-8 full sentences (~85-110 words)**
that genuinely advances the plot (new action, dialogue, or revelation — never
filler or repetition). Across all {scenes} scenes this should total
~4600-5400 words. The English here is translated into a more compact target
language, so err LONGER — aim high to land a ~20+ minute finished video. Do not
summarize or rush the ending; pace it like a 20+ minute narrated story with a
slow build and a chilling final twist.

Also design a THUMBNAIL CONCEPT that best sells THIS specific video: pick the
single most click-worthy visual subject from the story and a 2-5 word hook.

Every image_prompt MUST begin with this exact art-style prefix so all scenes
look like one production: "{art_style}". Keep characters/objects visually
consistent by describing them the same way each time.

Return ONLY valid JSON, no prose:
{{
  "title": "<catchy title in {language_name}>",
  "title_translit": "<roman transliteration, or repeat title if already latin>",
  "description": "<2-3 line description with natural keywords>",
  "tags": ["...", "..."],            // 10-15 search tags for this niche
  "thumbnail": {{
     "subject": "<vivid English description of the thumbnail's main visual — a
                 person/object/scene with strong emotion, fit for this niche>",
     "hook": "<2-5 word on-image hook in {language_name}>",
     "mood": "<color/lighting mood, e.g. 'dark red/teal, dramatic' or
              'bright warm, appetizing'>"
  }},
  "scenes": [
    {{"id": 1, "narration": "<5-8 sentences in ENGLISH, ~85-110 words>",
      "image_prompt": "<art-style prefix + this scene, detailed>"}}
  ]
}}"""

USER_TEMPLATE = "Create the next video. {theme}Make it genuinely original."


@dataclass
class Scene:
    id: int
    narration: str
    image_prompt: str
    duration_seconds: float | None = None   # optional override (used by muted)


@dataclass
class ThumbnailConcept:
    subject: str
    hook: str
    mood: str = ""


@dataclass
class StoryScript:
    title: str
    title_translit: str
    description: str
    tags: list[str]
    thumbnail: ThumbnailConcept
    scenes: list[Scene] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _strip_fence(text: str) -> str:
    """Reduce a model response to the JSON object it contains.

    Handles a leading ```json fence and any prose the CLI prints around the
    object by clipping to the outermost braces.
    """
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.lstrip().lower().startswith("json"):
            text = text.lstrip()[4:]
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    return text.strip()


def _parse_script_json(text: str) -> dict:
    """Parse the model's JSON, recovering from a truncated scene array.

    Long-form generation can stop mid-`scenes` if it hits the output ceiling,
    leaving an unparseable tail. Rather than fail the whole video, salvage the
    complete scenes already produced by closing the array/object at the last
    well-formed scene object (`...}` followed by `,` or `]`).
    """
    cleaned = _strip_fence(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    # Salvage: cut to the last complete scene object and re-close the JSON.
    last = cleaned.rfind("}")
    while last != -1:
        candidate = cleaned[:last + 1] + "]}"
        try:
            data = json.loads(candidate)
            if data.get("scenes"):
                print(f"  WARN: script JSON truncated; salvaged "
                      f"{len(data['scenes'])} complete scene(s)")
                return data
        except json.JSONDecodeError:
            pass
        last = cleaned.rfind("}", 0, last)
    # Re-raise the original error if nothing salvageable.
    return json.loads(cleaned)


def _complete(prompt: str, *, use_cli: bool, model: str, api_key: str | None) -> str:
    """Run one prompt via the claude CLI (preferred) with an API fallback."""
    if use_cli:
        try:
            from ..clients import claude_cli
            if claude_cli.cli_available():
                return claude_cli.complete(prompt)
        except Exception as e:  # noqa: BLE001
            print(f"  claude CLI failed ({e}); falling back to API")
    return _api_complete(model, api_key, messages=[{"role": "user", "content": prompt}])


def _api_complete(model: str, api_key: str | None, *, system: str | None = None,
                  messages: list, max_tokens: int = 32000) -> str:
    """Anthropic API call via streaming. Large max_tokens (long-form scripts)
    can exceed the SDK's 10-minute non-streaming cap, so we always stream."""
    from anthropic import Anthropic
    client = Anthropic(api_key=api_key or os.environ["ANTHROPIC_API_KEY"])
    kwargs = {"model": model, "max_tokens": max_tokens, "messages": messages}
    if system is not None:
        kwargs["system"] = system
    text = ""
    with client.messages.stream(**kwargs) as stream:
        for chunk in stream.text_stream:
            text += chunk
    return text.strip()


def _json_array(text: str) -> list:
    """Extract a JSON array from a model response (handles fences/prose)."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("```", 2)[1]
        if t.lstrip().lower().startswith("json"):
            t = t.lstrip()[4:]
    i, j = t.find("["), t.rfind("]")
    if i != -1 and j != -1 and j > i:
        t = t[i:j + 1]
    return json.loads(t)


def translate_narrations(narrations: list[str], language_name: str, *,
                         use_cli: bool, model: str, api_key: str | None) -> list[str]:
    """Translate English scene narrations into natural spoken `language_name`.

    Batched into one call for consistent voice/flow; on any parse or count
    mismatch, falls back to translating scene-by-scene so one bad scene never
    breaks the whole video.
    """
    n = len(narrations)
    sys = (f"You are a professional {language_name} translator for emotional "
           f"horror-story voiceovers. Translate each English narration into "
           f"natural, idiomatic, SPOKEN {language_name} in its native script. "
           f"Preserve meaning, tone, suspense and roughly the same length. Do "
           f"NOT merge, split, add or drop items. Return ONLY a JSON array of "
           f"exactly {n} strings in the same order — no prose, no keys.")
    try:
        out = _json_array(_complete(sys + "\n\n" + json.dumps(narrations, ensure_ascii=False),
                                    use_cli=use_cli, model=model, api_key=api_key))
        if isinstance(out, list) and len(out) == n and all(isinstance(s, str) and s.strip() for s in out):
            return out
        print(f"  WARN: batch translation returned {len(out) if isinstance(out, list) else '?'}"
              f"/{n}; falling back to per-scene")
    except Exception as e:  # noqa: BLE001
        print(f"  WARN: batch translation failed ({e}); per-scene fallback")

    result: list[str] = []
    one = (f"Translate this English horror-story narration into natural, spoken "
           f"{language_name} (native script). Return ONLY the translation, no quotes, no prose:\n\n")
    for s in narrations:
        try:
            result.append(_complete(one + s, use_cli=use_cli, model=model, api_key=api_key).strip())
        except Exception:  # noqa: BLE001 — keep English rather than abort
            result.append(s)
    return result


def generate_script(channel: dict | None = None, theme: str | None = None,
                    model: str = DEFAULT_MODEL, api_key: str | None = None,
                    use_cli: bool = False) -> StoryScript:
    profile = {**DEFAULT_PROFILE, **(channel or {})}
    system = SYSTEM_TEMPLATE.format(**profile)
    user = USER_TEMPLATE.format(theme=(theme + " ") if theme else "")

    # Generate + parse with retries — an occasional response is valid JSON but
    # missing the scenes array (KeyError 'scenes'), which used to fail the whole
    # video. Try the CLI first, then fall back to the API; retry on bad output.
    data: dict | None = None
    last_err: Exception | None = None
    for attempt in range(3):
        text: str | None = None
        if use_cli and attempt == 0:
            try:
                from ..clients import claude_cli
                if claude_cli.cli_available():
                    text = claude_cli.complete(f"{system}\n\n{user}")
            except Exception as e:  # noqa: BLE001 — fall back to API on any CLI error
                print(f"  claude CLI script gen failed ({e}); falling back to API")
                text = None
        if text is None:
            text = _api_complete(model, api_key, system=system,
                                 messages=[{"role": "user", "content": user}])
        try:
            cand = _parse_script_json(text)
            if cand.get("scenes") and cand.get("title"):
                data = cand
                break
            last_err = ValueError("script JSON missing 'scenes'/'title'")
        except Exception as e:  # noqa: BLE001
            last_err = e
        print(f"  script gen attempt {attempt + 1} unusable ({last_err}); retrying")
    if data is None:
        raise RuntimeError(f"script generation failed after retries: {last_err}")
    # Build scenes defensively — an occasional scene omits image_prompt (or
    # narration); fall back to the channel art-style prompt rather than crash.
    art = profile.get("art_style", "cinematic, atmospheric, high quality")
    scenes = []
    for i, s in enumerate(data["scenes"], 1):
        narration = (s.get("narration") or s.get("narration_hi") or "").strip()
        image_prompt = (s.get("image_prompt") or "").strip() or \
            f"{art}, atmospheric scene illustrating: {narration[:160] or 'the story'}"
        if not narration and not s.get("image_prompt"):
            continue  # wholly empty scene — skip
        scenes.append(Scene(id=s.get("id", i), narration=narration,
                            image_prompt=image_prompt,
                            duration_seconds=s.get("duration_seconds")))
    if not scenes:
        raise RuntimeError("script generation produced no usable scenes")

    # Narration is authored in English for cleaner grammar, then translated into
    # the channel language for the voiceover + captions. Skip for English channels.
    lang = (profile.get("language") or "").lower()
    if lang and lang != "en":
        lang_name = profile.get("language_name") or lang
        print(f"  translating {len(scenes)} scene narrations -> {lang_name}")
        translated = translate_narrations([s.narration for s in scenes], lang_name,
                                          use_cli=use_cli, model=model, api_key=api_key)
        for sc, t in zip(scenes, translated):
            sc.narration = t

    th = data.get("thumbnail", {})
    return StoryScript(
        title=data["title"], title_translit=data.get("title_translit", data["title"]),
        description=data["description"], tags=data["tags"],
        thumbnail=ThumbnailConcept(subject=th.get("subject", ""),
                                   hook=th.get("hook", ""), mood=th.get("mood", "")),
        scenes=scenes,
    )
