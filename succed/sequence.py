"""Multi-touch owner sequence, queued as drafts for human approval. Nothing is ever sent.

Structure adapted from run-cycle in nicogoldberg1-rgb/opensourcing-release (MIT): Email 1 first
(Day 0) so a LinkedIn note on Day 1 can truthfully say "I just emailed you"; follow-ups reply in
the same thread; a physical letter lands the same week as Email 1 (the highest-response touch)
but only for contacts a human selected from the ranked list. Follow-up rules from the cold-email
skill in alirezarezvani/claude-skills (MIT): each follow-up needs a new angle, never "just
checking in". Activation is always a human action outside Succed.
"""
from __future__ import annotations

from typing import Optional

from . import outreach
from .copy_check import OutreachCopy, check as check_copy
from .models import Contact
from .store import Store

# day offsets; Day 0 = when a human approves and sends Email 1
EMAIL_PLAN = [("owner_outreach", "email", 0), ("linkedin_note", "linkedin", 1),
              ("email_followup", "email", 7), ("email_followup", "email", 14)]
LINKEDIN_ONLY_PLAN = [("linkedin_note", "linkedin", 0)]
LETTER = ("letter", "letter", 3)
NO_NEW_ANGLE = ("just checking in", "just following up", "solo quería saber", "solo hago seguimiento",
                "bumping this", "did you get my")


class SequenceError(ValueError):
    pass


def followups(copy: OutreachCopy, company_alias: str) -> list[str]:
    """Two follow-ups, each with a new angle (no 'just checking in'). Hardcoded names, no merge tags."""
    es = copy.language.lower().startswith("es")
    if es:
        f1 = (f"Re: {copy.email1_subject}\n\nUna pregunta concreta sobre {company_alias}: "
              "¿ha pensado en cómo le gustaría que fuera la próxima etapa de la empresa, y qué rol le gustaría tener? "
              "Si no es el momento, una respuesta corta me basta.")
        f2 = (f"{copy.sign_off}\n\nSi conversar ahora no le sirve, ¿hay otra persona en su entorno con quien "
              "debería hablar? Y si prefiere que no le escriba más, basta con responder \"no\".")
    else:
        f1 = (f"Re: {copy.email1_subject}\n\nOne concrete question about {company_alias}: have you thought about "
              "what the next chapter should look like, and what role you'd want in it? If the timing is wrong, a one-line reply is plenty.")
        f2 = (f"{copy.sign_off}\n\nIf now isn't useful, is there someone close to the business I should speak with instead? "
              "And if you'd rather I didn't write again, just reply \"no\".")
    for f in (f1, f2):
        if any(p in f.lower() for p in NO_NEW_ANGLE):
            raise SequenceError("follow-up without a new angle")
    return [f1, f2]


def plan(contact: Contact, copy: OutreachCopy, company_alias: str, country: str,
         letter_selected: bool = False, word_range: Optional[tuple[int, int]] = None) -> dict:
    channel = (contact.recommended_channel or "none").lower()
    if channel == "none":
        return {"contact_id": contact.contact_id, "channel": channel, "steps": [], "copy_check": None,
                "blocked": "no usable channel (unverified email, no personal LinkedIn, no mailing address)"}
    cc = check_copy(copy, channel, country, word_range)
    if not cc["passed"]:
        return {"contact_id": contact.contact_id, "channel": channel, "steps": [], "copy_check": cc,
                "blocked": "copy failed checks"}
    steps = []
    if channel == "email":
        f1, f2 = followups(copy, company_alias)
        bodies = [f"{copy.email1_subject}\n\n{copy.email1_body}", copy.linkedin_note, f1, f2]
        for (kind, ch, day), body in zip(EMAIL_PLAN, bodies):
            if ch == "linkedin" and (not body or "linkedin.com/in/" not in contact.linkedin_url.lower()):
                continue
            steps.append({"kind": kind, "channel": ch, "day": day, "body": body})
    elif channel == "linkedin-only":
        steps.append({"kind": "linkedin_note", "channel": "linkedin", "day": 0, "body": copy.linkedin_note})
    if (letter_selected or channel == "letter-only") and copy.letter_hook and contact.mailing_address:
        steps.append({"kind": LETTER[0], "channel": LETTER[1], "day": LETTER[2] if channel == "email" else 0,
                      "body": copy.letter_hook})
    return {"contact_id": contact.contact_id, "channel": channel, "steps": steps, "copy_check": cc, "blocked": None}


def queue(store: Store, searcher_id: str, contact: Contact, seq: dict) -> list[int]:
    """Create one pending draft per step. A letter draft costs nothing; postage is checked against
    the letters_live_usd cap (ships at 0) when a human approves it (outreach.approve)."""
    if seq.get("blocked"):
        raise SequenceError(seq["blocked"])
    return [outreach.create_draft(store, s["kind"], searcher_id, contact.company_id, s["body"],
                                  contact_id=contact.contact_id, channel=s["channel"], send_day=s["day"])
            for s in seq["steps"]]
