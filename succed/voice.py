"""Bring-your-own-voice profiles for searchers.

Idea adapted from the `byo-voice` skill in nicogoldberg1-rgb/opensourcing-release (MIT):
the outreach-writer agent derives a profile of PATTERNS (structure, length, tone, signature
moves) from 3-10 of the searcher's own past emails. The profile is what persists, never the
raw emails, and it never invents an identity the searcher did not supply.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
VOICE_DIR = Path(os.environ.get("SUCCED_VOICE_DIR", ROOT / "data" / "private" / "voice"))

NEUTRAL_DEFAULT = """# Voice profile: neutral default (NOT personalized)
_No samples provided. Run /setup-voice with 3-10 of your own past emails to make this yours._

## Structure
- Opener: one specific, true line about the company
- Body: one honest sentence on who you are and why you are writing
- Ask: a soft "would you be open to a short conversation?"
- Sign-off: "Saludos," / "Best," + name

## Length & format
- Typical length: 90-150 words, 2-3 short paragraphs, no bullets

## Tone
- Register: warm, direct, plain language, first person

## Identity (for the Email 1 bio)
- not supplied
"""


class VoiceProfileError(ValueError):
    pass


def _path(searcher_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", searcher_id):
        raise VoiceProfileError("invalid searcher id")
    return VOICE_DIR / f"{searcher_id}.md"


def save(searcher_id: str, profile_md: str) -> dict:
    """Store a derived profile. Refuses anything that looks like raw emails rather than patterns."""
    text = profile_md.strip()
    if not text.startswith("# Voice profile"):
        raise VoiceProfileError("profile must start with '# Voice profile' (use the template in the outreach-writer agent)")
    if len(re.findall(r"^(subject|asunto|from|de|to|para):", text, re.I | re.M)) >= 2:
        raise VoiceProfileError("this looks like raw email text; store derived patterns only")
    if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text):
        raise VoiceProfileError("profile contains an email address; store patterns, not raw messages")
    if len(text) > 6000:
        raise VoiceProfileError("profile too long (max 6000 chars): keep patterns, not samples")
    p = _path(searcher_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text + "\n", encoding="utf-8")
    return {"ok": True, "path": str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p),
            "word_range": word_range(text)}


def load(searcher_id: str) -> tuple[str, str]:
    """-> (profile markdown, source) where source is the searcher id or 'neutral-default'."""
    p = _path(searcher_id)
    if p.exists():
        return p.read_text(encoding="utf-8"), searcher_id
    return NEUTRAL_DEFAULT, "neutral-default"


def word_range(profile_md: str) -> Optional[tuple[int, int]]:
    m = re.search(r"Typical length:\s*(\d+)\s*[-–]\s*(\d+)\s*words", profile_md, re.I)
    if not m:
        return None
    lo, hi = int(m.group(1)), int(m.group(2))
    # allow a 15% tolerance around the searcher's own habit
    return int(lo * 0.85), int(hi * 1.15)
