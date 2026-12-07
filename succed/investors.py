"""Co-investor shortlist for a searcher's acquisition equity (filling the syndicate gap).

Adapted from claude-investor-shortlist by Hectelion SA (MIT): structured brief first, multi-source
candidates, a 1-5 relevance score, an existing relationship as a score boost, and a pipeline tracked
stage by stage. Succed scores deterministically from the brief; contacts are never enriched
or emailed here (outreach to investors goes through the same human-approval drafts).
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

PIPELINE = ["identified", "first_email", "teaser", "nda", "memo", "call", "soft_commit", "commitment", "funded", "passed"]
TYPOLOGIES = ["search_fund_investor", "family_office", "hnwi", "pe_fund", "strategic", "public"]


class Investor(BaseModel):
    investor_id: str
    name: str
    typology: str
    countries: list[str] = Field(default_factory=list, description="where it invests")
    sectors: list[str] = Field(default_factory=list, description="empty = sector agnostic")
    ticket_min_usd_m: Optional[float] = None
    ticket_max_usd_m: Optional[float] = None
    search_fund_experience: bool = False
    relationship: bool = Field(False, description="the searcher or fund already knows them")
    stage: str = "identified"


class Brief(BaseModel):
    sector: str
    country: str
    equity_gap_usd_m: float = Field(..., description="acquisition equity still unfunded")
    typologies: list[str] = Field(default_factory=lambda: ["search_fund_investor", "family_office", "hnwi"])


def score(inv: Investor, b: Brief, min_share_of_gap: float = 0.10) -> dict:
    """min_share_of_gap: search-fund syndicates are many small tickets; 10% of the gap counts as a fit."""
    pts, why = 0.0, []
    if inv.typology in b.typologies:
        pts += 1.0
        why.append(f"typology {inv.typology}")
    if not inv.countries or b.country.upper() in {c.upper() for c in inv.countries}:
        pts += 1.0
        why.append("invests in this country")
    if not inv.sectors or b.sector.lower() in {s.lower() for s in inv.sectors}:
        pts += 1.0
        why.append("sector fit" if inv.sectors else "sector agnostic")
    lo, hi = inv.ticket_min_usd_m, inv.ticket_max_usd_m
    if hi is None:
        why.append("ticket unknown (no points)")
    elif hi >= min_share_of_gap * b.equity_gap_usd_m and (lo is None or lo <= b.equity_gap_usd_m):
        pts += 0.5
        why.append(f"ticket can cover >= {min_share_of_gap:.0%} of the gap")
    else:
        why.append("ticket does not fit the gap")
    if inv.search_fund_experience:
        pts += 0.5
        why.append("search-fund experience")
    if inv.relationship:
        pts += 1.0
        why.append("existing relationship")
    return {"investor_id": inv.investor_id, "name": inv.name, "score_1_5": max(1, min(5, round(pts))),
            "raw": pts, "why": why, "stage": inv.stage}


def shortlist(investors: list[Investor], b: Brief, top: int = 20) -> dict:
    rows = sorted((score(i, b) for i in investors), key=lambda r: (-r["raw"], r["name"]))[:top]
    capacity = sum(i.ticket_max_usd_m or 0 for i in investors
                   if i.investor_id in {r["investor_id"] for r in rows if r["score_1_5"] >= 4})
    return {"brief": b.model_dump(), "shortlist": rows, "pipeline_stages": PIPELINE,
            "max_capacity_of_score_4_plus_usd_m": round(capacity, 2),
            "covers_gap_if_all_commit": capacity >= b.equity_gap_usd_m}


def load_csv(path: str | Path) -> list[Investor]:
    out = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.append(Investor(
                investor_id=r["investor_id"], name=r["name"], typology=r["typology"],
                countries=[x for x in r.get("countries", "").split("|") if x],
                sectors=[x for x in r.get("sectors", "").split("|") if x],
                ticket_min_usd_m=float(r["ticket_min_usd_m"]) if r.get("ticket_min_usd_m") else None,
                ticket_max_usd_m=float(r["ticket_max_usd_m"]) if r.get("ticket_max_usd_m") else None,
                search_fund_experience=r.get("search_fund_experience", "").lower() in ("1", "true", "yes"),
                relationship=r.get("relationship", "").lower() in ("1", "true", "yes"),
                stage=r.get("stage") or "identified"))
    return out
