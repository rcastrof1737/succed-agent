"""Rank contacts before an expensive touch (physical letters).

Adapted from the `letter-rank` skill in nicogoldberg1-rgb/opensourcing-release (MIT).
Key ideas kept: unknown data scores a moderate 0.3 (never zero, never a penalty), independence
is a hard filter, small capped bonuses only re-order within a cluster, the coverage line is
always printed, and the human picks the cutoff: the engine only suggests tier breaks.
"""
from __future__ import annotations

from typing import Optional

from . import config
from .models import CompanyProfile
from .screening import ScreenResult


def _triangle(v: Optional[float], floor: float, peak: float, ceiling: float, unknown: float) -> float:
    if v is None:
        return unknown
    if v <= floor or v >= ceiling:
        return 0.0
    return (v - floor) / (peak - floor) if v <= peak else (ceiling - v) / (ceiling - peak)


def score_company(c: CompanyProfile, screen: Optional[ScreenResult] = None) -> dict:
    cfg = config.load("outreach_rank_v1")
    if screen and screen.status == "Fail":
        return {"company_id": c.company_id, "score": 0.0, "independent": False, "parts": {}}
    e = cfg["ebitda_usd_m"]
    ebitda_fit = _triangle(c.ebitda_usd_m, e["floor"], e["peak"], e["ceiling"], cfg["unknown_fit"])
    emp_fit = cfg["unknown_fit"]
    if c.employees is not None:
        emp_fit = next(w for mx, w in cfg["employee_bands"] if c.employees <= mx)
    vintage = 0.0
    if c.founded_year:
        vintage = next((b for yr, b in cfg["vintage_bonus"] if c.founded_year <= yr), 0.0)
    transition = cfg["transition_bonus"] if ((c.owner_transition_months or 0) >= 6 or (c.owner_age or 0) >= 60) else 0.0
    eff = 0.0
    if c.revenue_usd_m and c.employees:
        rpe = 1000 * c.revenue_usd_m / c.employees
        t = cfg["revenue_per_employee_kusd"]
        eff = 0.0 if rpe < t["low"] else (0.02 if rpe < t["high"] else cfg["efficiency_bonus_max"])
    w = cfg["weights"]
    total = w["ebitda"] * ebitda_fit + w["employees"] * emp_fit + vintage + transition + eff
    return {"company_id": c.company_id, "score": round(min(max(total, 0), 1.5), 3), "independent": True,
            "parts": {"ebitda_fit": round(ebitda_fit, 3), "employee_fit": emp_fit, "vintage": vintage,
                      "transition": transition, "efficiency": eff}}


def rank(companies: list[CompanyProfile], screens: dict[str, ScreenResult]) -> dict:
    cfg = config.load("outreach_rank_v1")
    rows = sorted((score_company(c, screens.get(c.company_id)) for c in companies), key=lambda r: -r["score"])
    n = len(companies)
    coverage = {
        "ebitda": f"{sum(c.ebitda_usd_m is not None for c in companies)}/{n}",
        "employees": f"{sum(c.employees is not None for c in companies)}/{n}",
        "founded_year": f"{sum(c.founded_year is not None for c in companies)}/{n}",
    }
    breaks = [i + 1 for i in range(len(rows) - 1) if rows[i]["score"] - rows[i + 1]["score"] >= cfg["tier_gap"]]
    return {"ranked": rows, "coverage": coverage, "suggested_cutoffs": breaks[:3],
            "note": "Suggested cutoffs only. A partner or searcher picks N; the engine never mails silently.",
            "config_version": cfg["version"]}
