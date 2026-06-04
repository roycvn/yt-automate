"""Run prompts through the local `claude` CLI binary instead of the Anthropic
HTTP API.

Why: the CLI bills against the user's Claude subscription (Pro/Max) rather than
per-token API credit, so high-volume script/SEO generation for the auto-upload
pipeline costs nothing extra. The API path stays as a fallback for environments
without the CLI (e.g. Railway, where you'd set ANTHROPIC_API_KEY instead).

Contract: `complete(prompt)` returns the model's text response. Raises
`ClaudeCliError` on any failure so callers can fall back to the API cleanly.
"""
from __future__ import annotations

import os
import shutil
import subprocess

# Long-form scripts (40 scenes, ~3.5k words) can take many minutes to generate;
# the old 300s default timed out. Allow an env override for headless/cron runs.
DEFAULT_TIMEOUT = int(os.environ.get("CLAUDE_CLI_TIMEOUT", "1200"))


class ClaudeCliError(RuntimeError):
    pass


def cli_available() -> bool:
    """True when a `claude` binary is on PATH."""
    return shutil.which("claude") is not None


def complete(prompt: str, *, model: str | None = None,
             timeout: int = DEFAULT_TIMEOUT) -> str:
    """Send one prompt to the claude CLI in headless mode and return its text.

    Uses `claude -p <prompt> --output-format text`, which prints only the
    final assistant message to stdout (no tool chatter, no banners). The CLI
    handles auth from the user's logged-in session — no API key needed.
    """
    binary = shutil.which("claude")
    if not binary:
        raise ClaudeCliError("claude CLI not found on PATH")

    cmd = [binary, "-p", prompt, "--output-format", "text"]
    if model:
        cmd += ["--model", model]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as e:
        raise ClaudeCliError(f"claude CLI timed out after {timeout}s") from e
    except OSError as e:
        raise ClaudeCliError(f"claude CLI failed to launch: {e}") from e

    if proc.returncode != 0:
        raise ClaudeCliError(
            f"claude CLI exited {proc.returncode}: {proc.stderr.strip()[:300]}"
        )
    out = (proc.stdout or "").strip()
    if not out:
        raise ClaudeCliError("claude CLI returned empty output")
    return out
