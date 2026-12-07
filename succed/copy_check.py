"""Deterministic checks on owner-outreach copy before it can be queued for human approval.

Adapted from the structural validation (gate G3.5) and the public humanizer list in the
`byo-voice` skill of nicogoldberg1-rgb/opensourcing-release (MIT, (c) 2026 Nicolas Goldberg).
Each rule there was added after a broken email shipped; the same failures apply here:
unexpanded merge tags, an over-length LinkedIn note, the sign-off pasted into Email 1,
an "I just emailed you" note sent to someone who got no email, and machine-sounding filler.
"""
from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field

from . import config

PLACEHOLDER = re.compile(r"\{\{[^}]*\}\}|\$\{?[A-Za-z_][A-Za-z0-9_]*\}?|<\s*(first_?name|company|name)\s*>|\[(first ?name|company|owner name|nombre|empresa)\]", re.I)
EMAILED_YOU = re.compile(r"(just|recently) (sent you an )?e-?mail|te escrib[ií] un correo|le envi[eé] un correo|le escrib[ií] por correo", re.I)


class OutreachCopy(BaseModel):
    """What the outreach-writer agent produces per contact."""
    contact_id: str
    company_id: str
    language: str = "es"
    email1_subject: str = ""
    email1_body: str = ""
    linkedin_note: str = ""
    sign_off: str = Field("", description="One-to-two sentence recognition line used in a later email, never in Email 1")
    letter_hook: str = Field("", description="Per-company paragraph for a physical letter, if letters are used")
    voice_profile: str = Field("", description="Which profile wrote it: searcher id, or 'neutral-default'")


def _words(text: str) -> int:
    return len(re.findall(r"\b[\w'’-]+\b", re.sub(r"<[^>]+>", " ", text or "")))


def check(copy: OutreachCopy, channel: str, country: str = "", word_range: Optional[tuple[int, int]] = None) -> dict:
    cfg = config.load("copy_rules")
    lo, hi = word_range or tuple(cfg["email_words"])
    errors: list[str] = []
    warnings: list[str] = []
    email_channel = channel == "email"
    fields = {"email1_subject": copy.email1_subject, "email1_body": copy.email1_body,
              "linkedin_note": copy.linkedin_note, "sign_off": copy.sign_off, "letter_hook": copy.letter_hook}

    for name, text in fields.items():
        if text and PLACEHOLDER.search(text):
            errors.append(f"{name}: unexpanded placeholder '{PLACEHOLDER.search(text).group(0)}' (write the real name)")
        low = (text or "").lower()
        for p in cfg["prohibited_claims"]:
            if p in low:
                errors.append(f"{name}: prohibited claim '{p}'")
        for p in cfg["filler_phrases"]:
            if p in low:
                warnings.append(f"{name}: filler phrase '{p}'")
        for w in cfg["ai_vocabulary"]:
            if re.search(rf"\b{re.escape(w)}\b", low):
                warnings.append(f"{name}: machine-sounding word '{w}'")
        for p in cfg["negative_parallelism"]:
            if p in low:
                warnings.append(f"{name}: 'not just X, it's Y' construction")
        if (text or "").count("—") > cfg["max_em_dashes"]:
            warnings.append(f"{name}: {text.count('—')} em dashes (max {cfg['max_em_dashes']})")

    if email_channel:
        if not copy.email1_body.strip() or not copy.email1_subject.strip():
            errors.append("email1: subject and body are required for the email channel")
        n = _words(copy.email1_body)
        if copy.email1_body and not (lo <= n <= hi):
            errors.append(f"email1_body: {n} words, outside the voice range {lo}-{hi}")
        if copy.sign_off and copy.sign_off.strip() and copy.sign_off.strip() in copy.email1_body:
            errors.append("email1_body: contains the sign-off line (it belongs in a later email)")
        if country.upper() in cfg["require_opt_out_for_countries"]:
            if not any(m in copy.email1_body.lower() for m in cfg["opt_out_markers"]):
                errors.append(f"email1_body: {country} contact needs an opt-out line (rule to confirm with counsel)")
    if copy.linkedin_note:
        if len(copy.linkedin_note) > cfg["linkedin_max_chars"]:
            errors.append(f"linkedin_note: {len(copy.linkedin_note)} chars > {cfg['linkedin_max_chars']}")
        if not email_channel and EMAILED_YOU.search(copy.linkedin_note):
            errors.append("linkedin_note: says an email was sent, but this contact gets no email (it would be false)")
    elif channel == "linkedin-only":
        errors.append("linkedin_note: required for a linkedin-only contact")
    if channel == "letter-only" and not copy.letter_hook.strip():
        errors.append("letter_hook: required for a letter-only contact")
    if copy.email1_body and copy.linkedin_note and copy.linkedin_note.strip() in copy.email1_body:
        warnings.append("linkedin_note repeats the email body")
    return {"contact_id": copy.contact_id, "passed": not errors, "errors": errors, "warnings": warnings,
            "email_words": _words(copy.email1_body), "linkedin_chars": len(copy.linkedin_note),
            "config_version": cfg["version"]}
