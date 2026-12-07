"""Diligence checklist and red-flag register for a search-fund acquisition.

Workstreams and status flow adapted from the dd-checklist skill in anthropics/financial-services
(private-equity plugin, Apache-2.0). Search-fund items added: owner transition, SBA/lender
requirements, seller note and rollover terms, and the economic EBITDA bridge. Citation rule from
zoharbabin/due-diligence-agents (Apache-2.0): every finding traces to a document, page and quote,
and the quote is checked against the extracted text.
"""
from __future__ import annotations

import re
from typing import Optional

STATUSES = ["not_started", "requested", "received", "in_review", "complete", "red_flag"]
SEVERITIES = ["deal_breaker", "significant", "manageable"]

BASE = {
    "financial": [("P0", "Quality of earnings: economic EBITDA bridge (reported -> seller-adjusted -> economic)"),
                  ("P0", "Revenue ties to bank deposits for 24-36 months"),
                  ("P0", "Normalized working capital peg (12-24 month average, seasonality)"),
                  ("P0", "Debt and debt-like items (leases, tax contingencies, severance, customer prepayments)"),
                  ("P1", "Capex: maintenance vs growth; capex vs D&A over 3+ years"),
                  ("P1", "Tax structure and exposure; asset vs share deal")],
    "commercial": [("P0", "Customer concentration: top-10 trend, renewal dates, end-buyer overlap"),
                   ("P0", "Recurring revenue: contractual vs behavioral, contract tenor, cohort retention"),
                   ("P1", "Pricing power: recent price increases and churn after them"),
                   ("P1", "Customer calls (at least 5, chosen by the buyer, not the seller)")],
    "owner_transition": [("P0", "Owner role map: relationships, licences, approvals held personally"),
                         ("P0", "Second-tier managers: retention plan and incentives"),
                         ("P0", "Transition agreement: months, role, non-compete, earn-out/seller-note link"),
                         ("P1", "Single points of knowledge below the owner")],
    "legal": [("P0", "Corporate structure, cap table, liens"),
              ("P0", "Material contracts: change-of-control and assignment clauses"),
              ("P1", "Litigation, labour claims, regulatory permits"),
              ("P1", "IP and data-protection compliance (GDPR / Chile Law 21.719 / US state laws)")],
    "financing": [("P0", "Lender debt-capacity check at the proposed price (DSCR)"),
                  ("P0", "SBA 7(a) eligibility confirmed by the lender (US only, if used)"),
                  ("P1", "Seller note terms: subordination, standby, interest, maturity"),
                  ("P1", "Covenant definitions and headroom in the downside case")],
    "people_it": [("P1", "Org chart, payroll benchmarks, key-employee retention"),
                  ("P1", "IT systems, cybersecurity basics, data backups")],
}
SECTOR_ADDONS = {
    "software": [("P0", "ARR quality, cohort and logo retention, hosting cost"), ("P1", "Security posture (SOC 2 or equivalent)")],
    "saas": [("P0", "ARR quality, cohort and logo retention, hosting cost"), ("P1", "Deferred revenue on annual billing")],
    "healthcare_services": [("P0", "Licences, reimbursement and payor mix"), ("P0", "Clinical regulatory compliance")],
    "manufacturing": [("P0", "Equipment condition and replacement schedule"), ("P1", "Environmental and safety record")],
    "distribution": [("P0", "Supplier concentration and exclusivity terms"), ("P1", "Inventory ageing and obsolescence")],
    "testing_inspection": [("P0", "Accreditations held by the company, not the founder"), ("P1", "Equipment calibration records")],
    "b2b_services": [("P0", "Contract renewal calendar and termination-for-convenience clauses")],
}


def checklist(sector: str) -> list[dict]:
    items = []
    for ws, rows in BASE.items():
        items += [{"workstream": ws, "priority": p, "item": t, "status": "not_started", "owner": "", "notes": ""}
                  for p, t in rows]
    items += [{"workstream": "sector", "priority": p, "item": t, "status": "not_started", "owner": "", "notes": ""}
              for p, t in SECTOR_ADDONS.get(sector.lower(), [])]
    return items


def progress(items: list[dict]) -> dict:
    by_ws: dict[str, list[dict]] = {}
    for i in items:
        by_ws.setdefault(i["workstream"], []).append(i)
    return {ws: {"complete_pct": round(100 * sum(x["status"] == "complete" for x in rs) / len(rs)),
                 "p0_open": sum(x["priority"] == "P0" and x["status"] != "complete" for x in rs),
                 "red_flags": sum(x["status"] == "red_flag" for x in rs)} for ws, rs in by_ws.items()}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[“”\"'’]", "", s.lower())).strip()


def verify_citation(source_text: str, quote: str) -> bool:
    """True if the quoted evidence actually appears in the source (whitespace/quote-insensitive)."""
    q = _norm(quote)
    return bool(q) and q in _norm(source_text)


def red_flag(what: str, workstream: str, severity: str, document: str, page: str, quote: str,
             source_text: Optional[str] = None, mitigant: str = "", price_impact: str = "") -> dict:
    if severity not in SEVERITIES:
        raise ValueError(f"severity must be one of {SEVERITIES}")
    verified = verify_citation(source_text, quote) if source_text is not None else None
    if verified is False:
        raise ValueError(f"Citation not found in {document} p.{page}: the quote must be copied from the source")
    return {"what": what, "workstream": workstream, "severity": severity, "document": document, "page": page,
            "quote": quote, "citation_verified": verified, "mitigant": mitigant, "price_or_terms_impact": price_impact}
