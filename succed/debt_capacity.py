"""Lender view of a deal: cash available for debt, supported price, and SBA 7(a) checks.

Method adapted from LIVMO's buyer-debt-capacity calculator (github.com/livmo-public/exit-engineering,
tools under MIT). A lender sizes a loan on cash flow after the costs of running the business:
EBITDA + evidenced add-backs - deductions - replacement operator salary - maintenance capex.
SBA 7(a) is evaluated only for US deals and only as an option whose eligibility a lender must confirm.
"""
from __future__ import annotations

from typing import Optional

from . import config


def annuity_factor(rate: float, years: float) -> float:
    """Yearly payment per $1 of loan."""
    if years <= 0:
        raise ValueError("term must be positive")
    if rate == 0:
        return 1 / years
    return rate / (1 - (1 + rate) ** -years)


def capacity(ebitda_usd_m: float, operator_salary_usd_m: float, maintenance_capex_usd_m: float,
             add_backs_usd_m: float = 0.0, deductions_usd_m: float = 0.0,
             bank_share: float = 0.70, bank_rate: float = 0.105, bank_years: float = 10,
             seller_note_share: float = 0.10, seller_rate: float = 0.06, seller_years: float = 5,
             seller_note_full_standby: bool = False, dscr_target: float = 1.25,
             asking_price_usd_m: Optional[float] = None, country: str = "US",
             sba_eligibility_confirmed: bool = False) -> dict:
    """All rates and terms are deal ASSUMPTIONS the user must set; defaults are illustrative."""
    if operator_salary_usd_m is None:
        raise ValueError("operator salary is required: a buyer must pay someone to run the business")
    cash = ebitda_usd_m + add_backs_usd_m - deductions_usd_m - operator_salary_usd_m - maintenance_capex_usd_m
    if cash <= 0:
        return {"cash_available_usd_m": round(cash, 3), "supported_price_usd_m": None,
                "status": "No cash available for debt"}
    max_service = cash / dscr_target
    per_dollar = bank_share * annuity_factor(bank_rate, bank_years)
    if seller_note_share and not seller_note_full_standby:
        per_dollar += seller_note_share * annuity_factor(seller_rate, seller_years)
    supported = max_service / per_dollar
    out = {"cash_available_usd_m": round(cash, 3), "max_annual_debt_service_usd_m": round(max_service, 3),
           "supported_price_usd_m": round(supported, 2), "max_bank_loan_usd_m": round(supported * bank_share, 2),
           "dscr_target": dscr_target, "assumptions": {"bank_share": bank_share, "bank_rate": bank_rate,
           "bank_years": bank_years, "seller_note_share": seller_note_share, "seller_rate": seller_rate,
           "seller_years": seller_years, "seller_note_full_standby": seller_note_full_standby}}
    price = asking_price_usd_m
    if price:
        service_at_ask = price * per_dollar
        cov = cash / service_at_ask
        out.update({"asking_price_usd_m": price, "coverage_at_ask": round(cov, 2),
                    "gap_to_supported_usd_m": round(price - supported, 2),
                    "status": "Not financeable at these terms" if cov < dscr_target
                    else "Tight" if cov < dscr_target + 0.15 else "Financeable"})
    out["sba_7a"] = sba_checks(price or supported, bank_share, bank_years, seller_note_share,
                               seller_note_full_standby, country, sba_eligibility_confirmed)
    return out


def sba_checks(price_usd_m: float, bank_share: float, bank_years: float, seller_note_share: float,
               seller_note_full_standby: bool, country: str, eligibility_confirmed: bool) -> dict:
    if country.upper() != "US":
        return {"applicable": False, "note": "SBA 7(a) is a US program; use local bank, seller and subordinated debt"}
    f = config.load("financing/sba_7a")
    warnings = []
    equity_share = max(0.0, 1 - bank_share - seller_note_share)
    standby_credit = min(seller_note_share, f["min_equity_injection"] * f["standby_note_max_share_of_injection"]) \
        if seller_note_full_standby else 0.0
    if equity_share + standby_credit < f["min_equity_injection"]:
        warnings.append(f"Equity injection {100 * (equity_share + standby_credit):.0f}% < required "
                        f"{100 * f['min_equity_injection']:.0f}%")
    if price_usd_m * bank_share * 1e6 > f["max_loan_usd"]:
        warnings.append(f"Bank loan US${price_usd_m * bank_share:.2f}M exceeds the 7(a) maximum of "
                        f"US${f['max_loan_usd'] / 1e6:.0f}M: needs another lender or a smaller loan")
    if bank_years > f["max_term_years_no_real_estate"]:
        warnings.append(f"Term {bank_years}y > {f['max_term_years_no_real_estate']}y limit without real estate")
    if price_usd_m * 1e6 >= f["qoe_required_at_price_usd"]:
        warnings.append("Price >= US$3M: the lender must obtain an independent Quality of Earnings report")
    if not eligibility_confirmed:
        warnings.append("Borrower/deal eligibility (ownership, control, citizenship/residency, size) NOT confirmed: "
                        "SBA is an option only after a lender confirms it")
    return {"applicable": True, "eligibility_confirmed": eligibility_confirmed, "warnings": warnings,
            "rules_version": f["sop_version"], "verify_before_use": f["verify_before_use"]}
