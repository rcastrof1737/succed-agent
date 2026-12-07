"""Pass / Fail / Flag screen that runs before scoring and matching.

Adapted from the `screen-companies` skill in nicogoldberg1-rgb/opensourcing-release
(MIT, (c) 2026 Nicolas Goldberg). Four criteria:

1. Business fit: is the thesis niche the company's PRIMARY business?
2. Not acquired: no acquisition or merger on record.
3. No institutional capital: no VC/PE money, no corporate parent, not public.
4. Owner findable: a current owner/CEO-level contact is identified.

Two lessons carried over from that repo's field testing:
- `private_unknown` ownership means "we don't know", never "founder-owned".
- Data sources over-report founder ownership (they miss private M&A and PE roll-ups), so a
  company needs `ownership_verified == True` (a web or registry check) before it can be
  introduced. Unverified ownership is a Flag that holds the match, not a silent pass.
"""
from __future__ import annotations

from typing import Iterable, Optional

from pydantic import BaseModel, Field

from . import config
from .models import CompanyProfile, Contact, Thesis

CFG = "screening_v1"
PASS, FAIL, FLAG = "Pass", "Fail", "Flag"
OK, NO, UNKNOWN = "yes", "no", "?"


class ScreenResult(BaseModel):
    company_id: str
    status: str                                   # Pass | Fail | Flag
    business_fit: str = UNKNOWN                   # yes | no | ?
    not_acquired: str = UNKNOWN
    no_institutional_capital: str = UNKNOWN
    owner_found: str = UNKNOWN
    needs_ownership_webcheck: bool = False
    reasons: list[str] = Field(default_factory=list)
    config_version: str = ""


def _lower(xs: Iterable[str]) -> set[str]:
    return {x.lower() for x in xs}


def title_status(title: str, cfg: Optional[dict] = None) -> str:
    """TITLE_MATCH | TITLE_AMBIGUOUS | TITLE_MISMATCH (a VP or manager is flagged, never auto-dropped)."""
    cfg = cfg or config.load(CFG)
    t = (title or "").lower()
    if not t:
        return "TITLE_MISSING"
    # ambiguous first: "presidente del directorio" contains "presidente"
    if any(a in t for a in cfg["ambiguous_titles"]) and not any(
            o in t for o in ("ceo", "founder", "owner", "fundador", "dueñ", "gerente general")):
        return "TITLE_AMBIGUOUS"
    if any(o in t for o in cfg["owner_titles"]):
        return "TITLE_MATCH"
    return "TITLE_MISMATCH"


def screen(company: CompanyProfile, thesis: Optional[Thesis] = None,
           contacts: Optional[list[Contact]] = None) -> ScreenResult:
    cfg = config.load(CFG)
    r = ScreenResult(company_id=company.company_id, status=PASS, config_version=cfg["version"])
    fails: list[str] = []
    flags: list[str] = []

    # 1. Business fit ---------------------------------------------------------
    if company.flags.get("not_primary_business"):
        r.business_fit = NO
        fails.append("Business fit: the thesis niche is not the company's primary business")
    elif thesis and (thesis.sectors or thesis.keywords):
        sect = company.sector.lower() in _lower(thesis.sectors)
        kw = any(k.lower() in (company.description or "").lower() for k in thesis.keywords)
        r.business_fit = OK if (sect or kw) else NO
        if not (sect or kw):
            fails.append(f"Business fit: sector '{company.sector}' is outside the thesis")
    else:
        flags.append("Business fit: no thesis given, check manually")

    # 2. Acquisition status ---------------------------------------------------
    deal = (company.last_deal_type or "").lower()
    if company.acquired or deal in cfg["acquisition_deal_types"]:
        r.not_acquired = NO
        fails.append(f"Acquired ({company.last_deal_type or 'acquired=true'})")
    elif company.acquired is False or company.ownership_verified:
        r.not_acquired = OK
    else:
        r.not_acquired = UNKNOWN

    # 3. Institutional capital ------------------------------------------------
    own = (company.ownership_type or "").lower()
    funding = company.total_funding_usd_m or 0
    inst_reasons = []
    if own in cfg["institutional_ownership_types"]:
        inst_reasons.append(f"ownership_type={own}")
    if company.parent_company:
        inst_reasons.append(f"parent company: {company.parent_company}")
    if deal in cfg["institutional_deal_types"]:
        inst_reasons.append(f"last deal: {deal}")
    if company.investors:
        inst_reasons.append(f"investors: {', '.join(company.investors[:3])}")
    if funding > 0 and deal not in cfg["unclear_deal_types"]:
        inst_reasons.append(f"total funding US${funding}M")
    if company.flags.get("distressed"):
        inst_reasons.append("distressed")
    if inst_reasons:
        r.no_institutional_capital = NO
        fails.append("Institutional capital: " + "; ".join(inst_reasons))
    elif funding > 0 and deal in cfg["unclear_deal_types"]:
        r.no_institutional_capital = UNKNOWN
        flags.append(f"Unclear funding ({deal}, US${funding}M): check source of capital")
    elif company.ownership_verified is True:
        r.no_institutional_capital = OK
    elif company.ownership_verified is False:
        r.no_institutional_capital = NO
        fails.append("Ownership check found no individual/family owner")
    else:
        r.no_institutional_capital = UNKNOWN
        src = company.source.split(":")[0].lower()
        if src in _lower(cfg["ownership_webcheck_required_for_sources"]) or own in cfg["unknown_ownership_types"]:
            r.needs_ownership_webcheck = True
            flags.append("Ownership not verified: run the ownership web check before any introduction"
                         + (" (private_unknown is not founder-owned)" if own in ("private_unknown", "unknown") else ""))

    # 4. Owner findability ----------------------------------------------------
    owners = [c for c in (contacts or []) if c.company_id == company.company_id]
    if any(title_status(c.title, cfg) == "TITLE_MATCH" for c in owners):
        r.owner_found = OK
    elif owners:
        r.owner_found = UNKNOWN
        flags.append("Owner unclear: only non-owner titles found (keep, review by hand)")
    else:
        r.owner_found = UNKNOWN
        flags.append("No owner contact yet: run find-contacts")

    if fails:
        r.status = FAIL
    elif any("Ownership not verified" in f or "Unclear funding" in f or "Business fit" in f for f in flags):
        r.status = FLAG
    r.reasons = fails + flags
    return r


def blocks_introduction(s: Optional[ScreenResult]) -> Optional[str]:
    """Reason a match must not be introduced yet, or None. Missing contacts alone don't block
    matching: the searcher can still evaluate the company; contacts gate outreach instead."""
    if s is None:
        return None
    if s.status == FAIL:
        return "screen failed: " + "; ".join(s.reasons[:2])
    if s.needs_ownership_webcheck:
        return "ownership not verified yet"
    if s.status == FLAG:
        return "screen flagged: " + "; ".join(x for x in s.reasons if "contact" not in x.lower())[:200]
    return None
