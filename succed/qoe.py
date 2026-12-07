"""Economic EBITDA bridge: reported -> seller-adjusted -> economic (the number to underwrite).

Method adapted from the cim-red-flag-reviewer skill in andreworia/claude-finance-skills (MIT):
"every CIM is a sales document". Each seller add-back is accepted, rejected or partially
accepted with a reason; the gap between seller-adjusted and economic EBITDA is the single most
important number in a CIM review (often 10-25% of the headline). Lender-side treatment of owner
pay (add it back only if an operator salary replaces it) follows LIVMO's buyer-debt-capacity
method (MIT tools).
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Decision = Literal["accept", "reject", "partial"]

# Add-back categories that usually recur or are real costs to a new owner (default: reject).
SUSPECT = {"recurring_one_off": "a 'one-time' item that appears in several years",
           "stock_comp": "stock-based pay is a real cost to a buyer",
           "run_rate_synergy": "run-rate savings not yet achieved",
           "pro_forma_acquisition": "full-year EBITDA of a business owned for part of the year",
           "capitalized_opex": "operating costs capitalized to lift EBITDA"}


class AddBack(BaseModel):
    label: str
    amount_usd_m: float
    category: str = Field("other", description="owner_comp | personal_expense | one_off | related_party | "
                                               + " | ".join(SUSPECT))
    decision: Optional[Decision] = None
    accepted_share: float = Field(1.0, ge=0, le=1, description="for partial decisions")
    evidence: str = Field("", description="document + page backing the add-back")
    reason: str = ""


def bridge(reported_ebitda: float, add_backs: list[AddBack], operator_salary_usd_m: Optional[float] = None,
           years_seen: Optional[dict[str, int]] = None) -> dict:
    """Return the bridge with every decision explained. Unevidenced add-backs are halved by default."""
    years_seen = years_seen or {}
    rows, seller_adj, economic = [], reported_ebitda, reported_ebitda
    owner_comp_total = 0.0
    for a in add_backs:
        seller_adj += a.amount_usd_m
        decision, share, reason = a.decision, a.accepted_share, a.reason
        if decision is None:
            if a.category in SUSPECT:
                decision, share, reason = "reject", 0.0, SUSPECT[a.category]
            elif a.category == "one_off" and years_seen.get(a.label, 1) >= 2:
                decision, share, reason = "reject", 0.0, f"appears in {years_seen[a.label]} years: recurring"
            elif not a.evidence:
                decision, share, reason = "partial", 0.5, "no supporting document: 50% until evidenced"
            else:
                decision, share, reason = "accept", 1.0, reason or "evidenced"
        elif decision == "accept":
            share = 1.0
        elif decision == "reject":
            share = 0.0
        if a.category == "owner_comp":
            owner_comp_total += a.amount_usd_m * share
        accepted = a.amount_usd_m * share
        economic += accepted
        rows.append({"label": a.label, "category": a.category, "claimed": a.amount_usd_m,
                     "accepted": round(accepted, 3), "decision": decision, "reason": reason,
                     "evidence": a.evidence or "none"})
    warnings = []
    if owner_comp_total > 0:
        if operator_salary_usd_m is None:
            warnings.append("Owner pay added back but no operator salary given: economic EBITDA is overstated "
                            "until a replacement CEO/GM cost is deducted")
        else:
            economic -= operator_salary_usd_m
            rows.append({"label": "Replacement operator salary", "category": "operator_salary",
                         "claimed": 0.0, "accepted": -operator_salary_usd_m, "decision": "deduct",
                         "reason": "a buyer must pay someone to do the owner's job", "evidence": "assumption"})
    gap = seller_adj - economic
    gap_pct = 100 * gap / seller_adj if seller_adj else 0.0
    if gap_pct > 10:
        warnings.append(f"Economic EBITDA is {gap_pct:.0f}% below the seller's adjusted figure: price on economic EBITDA")
    return {"reported": round(reported_ebitda, 3), "seller_adjusted": round(seller_adj, 3),
            "economic": round(economic, 3), "gap_usd_m": round(gap, 3), "gap_pct": round(gap_pct, 1),
            "rows": rows, "warnings": warnings}
