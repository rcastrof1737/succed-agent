"""Contact checks and the deliverability gate: a hard stop before any email reaches an owner.

The gate logic is adapted from lib/deliverability_gate.py in
nicogoldberg1-rgb/opensourcing-release (MIT License, (c) 2026 Nicolas Goldberg).
The lesson it encodes, from that repo's June 2026 incident (a 41% bounce batch):
classification without enforcement is worthless, and a verifier's "Risky" verdict is not
one thing. Catch-all servers accept mail; timeouts mean the mailbox could not be reached and
bounce often. Hard bounces damage the sending domain for every later campaign.

Succed is verifier-agnostic: it reads the raw verdict stored on each Contact
(`email_verification`) and never calls a verifier itself.
"""
from __future__ import annotations

from typing import Optional

from .models import CompanyProfile, Contact
from .screening import title_status

DEFAULT_MAX_BOUNCE_RATE = 0.05     # the commonly cited deliverability danger line
CATCHALL_WARN_SHARE = 0.30


def classify_verification(raw: Optional[str]) -> str:
    """-> deliverable | catchall | unconfirmed | undeliverable | unknown | missing"""
    if not raw:
        return "missing"
    v = str(raw).strip().lower()
    if v.startswith("deliverable") or v == "success":
        return "deliverable"
    if v.startswith("undeliverable") or v in ("mailboxdoesnotexist", "domainismisconfigured",
                                              "mailboxisdisabled", "smtpconnectiontimeout", "domainhasnullmx"):
        return "undeliverable"
    if v in ("serveriscatchall", "risky-catchall", "catchallvalidationtimeout", "catchall", "catch-all"):
        return "catchall"
    if "timeout" in v or "temporarilyunavailable" in v or "localendpointrejected" in v \
            or v in ("risky-timeout", "risky-unavailable"):
        return "unconfirmed"
    if v.startswith("risky"):
        return "unconfirmed"          # bare "risky": conservative
    return "unknown"


def linkedin_type(url: str) -> str:
    u = (url or "").lower()
    if "linkedin.com/in/" in u:
        return "personal"
    if "linkedin.com/company/" in u:
        return "company_page"        # wrong target: search for the person
    return "missing"


def check_contact(c: Contact, company: Optional[CompanyProfile]) -> dict:
    """Per-contact checks from the find-contacts skill: title, LinkedIn type, geography, email."""
    issues, warnings = [], []
    ts = title_status(c.title)
    if ts != "TITLE_MATCH":
        warnings.append(f"{ts}: '{c.title}' may not be the decision-maker (keep, review by hand)")
    li = linkedin_type(c.linkedin_url)
    if li == "company_page":
        warnings.append("LinkedIn URL is a company page, not the person")
    geo_mismatch = bool(company and c.location_country and c.location_country != company.country)
    if geo_mismatch:
        issues.append(f"GEOGRAPHY_MISMATCH: contact in {c.location_country}, company in {company.country}; "
                      "likely a same-name person at another firm. Do not use; re-research the owner.")
    v = classify_verification(c.email_verification) if c.email else "no_email"
    channel = recommended_channel(c, v, geo_mismatch, li)
    return {"contact_id": c.contact_id, "company_id": c.company_id, "title_status": ts, "linkedin": li,
            "verification": v, "recommended_channel": channel, "issues": issues, "warnings": warnings,
            "usable": not geo_mismatch}


def recommended_channel(c: Contact, verification: str, geo_mismatch: bool, li: str) -> str:
    if geo_mismatch:
        return "none"
    if c.recommended_channel:                      # a human decision wins
        return c.recommended_channel.lower()
    if verification in ("deliverable", "catchall"):
        return "email"
    if li == "personal":
        return "linkedin-only"
    if c.mailing_address:
        return "letter-only"
    return "none"


def _email_eligible(c: Contact) -> bool:
    if not (c.email or "").strip():
        return False                                # cannot bounce; not this gate's problem
    return (c.recommended_channel or "").lower() not in ("linkedin-only", "letter-only", "none", "linkedin")


def gate(contacts: list[Contact], strict: bool = False, max_bounce_rate: float = DEFAULT_MAX_BOUNCE_RATE) -> dict:
    """Deterministic gate over the set that would receive email. passed=False blocks every email step."""
    eligible = [c for c in contacts if _email_eligible(c)]
    buckets: dict[str, list[Contact]] = {k: [] for k in
                                         ("deliverable", "catchall", "unconfirmed", "undeliverable", "unknown", "missing")}
    for c in eligible:
        buckets[classify_verification(c.email_verification)].append(c)
    n = len(eligible)
    ids = lambda k: [c.contact_id for c in buckets[k]]  # noqa: E731
    v = []
    if buckets["undeliverable"]:
        v.append({"rule": "undeliverable_in_email_set", "severity": "fail", "contacts": ids("undeliverable"),
                  "fix": "Route to linkedin-only or letter-only, or drop."})
    if buckets["unconfirmed"]:
        v.append({"rule": "unconfirmed_in_email_set", "severity": "fail", "contacts": ids("unconfirmed"),
                  "fix": "The verifier could not reach these mailboxes; they bounce often. Route off email."})
    if buckets["missing"] or buckets["unknown"]:
        v.append({"rule": "unverified_in_email_set", "severity": "fail", "contacts": ids("missing") + ids("unknown"),
                  "fix": "Verify before any email. Never email an unverified address."})
    proj = (len(buckets["undeliverable"]) + len(buckets["unconfirmed"])) / n if n else 0.0
    if proj > max_bounce_rate:
        v.append({"rule": "bounce_rate_over_threshold", "severity": "fail", "projected_rate": round(proj, 3),
                  "threshold": max_bounce_rate, "fix": "Suppress undeliverable and unconfirmed addresses."})
    if strict and buckets["catchall"]:
        v.append({"rule": "catchall_blocked_strict", "severity": "fail", "contacts": ids("catchall"),
                  "fix": "Strict mode: route catch-all addresses off email."})
    elif buckets["catchall"] and n and len(buckets["catchall"]) / n > CATCHALL_WARN_SHARE:
        v.append({"rule": "high_catchall_share", "severity": "warn",
                  "share": round(len(buckets["catchall"]) / n, 3)})
    return {"passed": not any(x["severity"] == "fail" for x in v), "email_eligible": n,
            "counts": {k: len(b) for k, b in buckets.items()}, "projected_bounce_rate": round(proj, 3),
            "max_bounce_rate": max_bounce_rate, "strict": strict, "violations": v}


def route_contacts(contacts: list[Contact], companies: dict[str, CompanyProfile]) -> tuple[list[Contact], list[dict]]:
    """Apply checks and write recommended_channel onto each contact (the routing the gate enforces)."""
    routed, reports = [], []
    for c in contacts:
        rep = check_contact(c, companies.get(c.company_id))
        routed.append(c.model_copy(update={"recommended_channel": rep["recommended_channel"]}))
        reports.append(rep)
    return routed, reports
