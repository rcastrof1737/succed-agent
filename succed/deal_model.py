"""Deal-level LBO returns for a search-fund acquisition: sources & uses, yearly deleveraging,
returns attribution, covenant headroom, entry x exit sensitivity, bid ceiling and scenarios.

Method references (adapted, not copied):
- anthropics/financial-services, private-equity/returns-analysis (Apache-2.0): attribution into
  EBITDA growth, multiple change and debt paydown; transaction costs reduce Day-1 equity;
  2-way sensitivity tables.
- andreworia/claude-finance-skills, lbo-returns-analysis (MIT): internally consistent
  bear/base/bull, covenant headroom flagged below 15-20%, "bid ceiling" = the entry multiple at
  which base-case IRR falls below the target.
- alirezarezvani/claude-skills, passive-deal-screener (MIT): flag returns that depend mostly on
  exit multiple and leverage rather than operations (a "financing story").
All inputs are deal ASSUMPTIONS; nothing here is a forecast.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from typing import Optional

from .returns import irr_periodic


@dataclass(frozen=True)
class Deal:
    entry_ebitda_usd_m: float
    entry_multiple: float
    exit_multiple: Optional[float] = None          # default: exit at entry (most defensible)
    ebitda_growth: float = 0.08
    hold_years: int = 5
    senior_debt_x: float = 2.5                     # senior debt / EBITDA at close
    seller_note_x: float = 0.5
    senior_rate: float = 0.105
    seller_rate: float = 0.06
    fcf_conversion: float = 0.65                   # (EBITDA - taxes - capex - dNWC) / EBITDA, before interest
    fees_pct_ev: float = 0.03                      # 2-4% of EV is typical
    covenant_max_leverage: float = 3.5             # total debt / EBITDA
    target_irr: float = 0.25


def run(d: Deal) -> dict:
    exit_mult = d.exit_multiple if d.exit_multiple is not None else d.entry_multiple
    e0 = d.entry_ebitda_usd_m
    ev = e0 * d.entry_multiple
    fees = ev * d.fees_pct_ev
    senior, note = d.senior_debt_x * e0, d.seller_note_x * e0
    debt0 = senior + note
    equity = ev + fees - debt0
    if equity <= 0:
        raise ValueError("debt exceeds price plus fees: equity must be positive")
    years, ebitda = [], e0
    for t in range(1, d.hold_years + 1):
        ebitda *= 1 + d.ebitda_growth
        interest = senior * d.senior_rate + note * d.seller_rate
        fcf = ebitda * d.fcf_conversion - interest
        pay = max(0.0, fcf)
        pay_senior = min(senior, pay)
        senior -= pay_senior
        note -= min(note, pay - pay_senior)
        if fcf < 0:
            senior += -fcf                          # shortfall accretes to debt (stress signal)
        lev = (senior + note) / ebitda
        years.append({"year": t, "ebitda": round(ebitda, 3), "interest": round(interest, 3),
                      "fcf_after_interest": round(fcf, 3), "debt_end": round(senior + note, 3),
                      "leverage_x": round(lev, 2),
                      "covenant_headroom_pct": round(100 * (d.covenant_max_leverage - lev) / d.covenant_max_leverage, 1)})
    debt_t = senior + note
    exit_ev = ebitda * exit_mult
    exit_equity = exit_ev - debt_t
    moic = exit_equity / equity
    cfs = [-equity] + [0.0] * (d.hold_years - 1) + [exit_equity]
    irr = irr_periodic(cfs, periods_per_year=1) if exit_equity > 0 else -1.0
    growth = (ebitda - e0) * exit_mult
    multiple = (exit_mult - d.entry_multiple) * e0
    delever = debt0 - debt_t
    value_created = exit_equity - equity
    attribution = {"ebitda_growth": round(growth, 3), "multiple_change": round(multiple, 3),
                   "debt_paydown": round(delever, 3), "fees_drag": round(-fees, 3)}
    check = growth + multiple + delever - fees - value_created
    positive = sum(v for v in (growth, multiple, delever) if v > 0)
    financing_share = (max(multiple, 0) + max(delever, 0)) / positive if positive else 0.0
    flags = []
    if financing_share > 0.60:
        flags.append(f"Financing story: {100 * financing_share:.0f}% of value creation comes from multiple "
                     "expansion and debt paydown, not operations")
    if exit_mult > d.entry_multiple:
        flags.append(f"Exit multiple {exit_mult}x above entry {d.entry_multiple}x: base case should exit at entry")
    tight = [y for y in years if y["covenant_headroom_pct"] < 15]
    if tight:
        flags.append(f"Covenant headroom below 15% in year(s) {[y['year'] for y in tight]}")
    if any(y["fcf_after_interest"] < 0 for y in years):
        flags.append("Free cash flow does not cover interest in at least one year: debt accretes")
    return {"inputs": asdict(d), "sources_uses": {"enterprise_value": round(ev, 3), "fees": round(fees, 3),
            "senior_debt": round(d.senior_debt_x * e0, 3), "seller_note": round(d.seller_note_x * e0, 3),
            "equity": round(equity, 3), "total_uses": round(ev + fees, 3)},
            "years": years, "exit": {"ebitda": round(ebitda, 3), "multiple": exit_mult, "ev": round(exit_ev, 3),
            "net_debt": round(debt_t, 3), "equity": round(exit_equity, 3)},
            "moic": round(moic, 2), "irr_pct": round(100 * irr, 1), "attribution": attribution,
            "attribution_check": round(check, 6), "flags": flags}


def sensitivity(d: Deal, entries: list[float], exits: list[float]) -> list[dict]:
    """Entry x exit multiple grid: IRR% / MOIC per cell."""
    return [{"entry": en, **{f"exit_{ex}": f"{run(replace(d, entry_multiple=en, exit_multiple=ex))['irr_pct']}% / "
                            f"{run(replace(d, entry_multiple=en, exit_multiple=ex))['moic']}x" for ex in exits}}
            for en in entries]


def bid_ceiling(d: Deal, lo: float = 3.0, hi: float = 12.0, step: float = 0.1) -> Optional[float]:
    """Highest entry multiple at which the base case (exit at entry) still meets target IRR."""
    best, m = None, lo
    while m <= hi + 1e-9:
        r = run(replace(d, entry_multiple=round(m, 2), exit_multiple=None))
        if r["irr_pct"] / 100 >= d.target_irr:
            best = round(m, 2)
        m += step
    return best


def scenarios(d: Deal) -> dict:
    """Internally consistent cases: every bear input is conservative, every bull input optimistic."""
    base_exit = d.exit_multiple if d.exit_multiple is not None else d.entry_multiple
    cases = {
        "bear": replace(d, ebitda_growth=d.ebitda_growth - 0.08, exit_multiple=base_exit - 1.0,
                        fcf_conversion=d.fcf_conversion - 0.10),
        "base": replace(d, exit_multiple=base_exit),
        "bull": replace(d, ebitda_growth=d.ebitda_growth + 0.04, exit_multiple=base_exit + 0.5),
    }
    out = {}
    for k, c in cases.items():
        r = run(c)
        out[k] = {"growth": round(c.ebitda_growth, 3), "exit_multiple": c.exit_multiple,
                  "fcf_conversion": round(c.fcf_conversion, 2), "irr_pct": r["irr_pct"], "moic": r["moic"],
                  "min_covenant_headroom_pct": min(y["covenant_headroom_pct"] for y in r["years"]),
                  "flags": r["flags"]}
    return out
