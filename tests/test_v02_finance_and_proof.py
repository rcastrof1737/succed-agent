"""v0.2 deal finance, cycle proof run on hypothetical data, and repo consistency."""
import json
import re
from pathlib import Path

import pytest

from succed import benchmarks, budgets, debt_capacity as dc, deal_model as dm, diligence, investors, qoe
from succed.cycle import Cycle

ROOT = Path(__file__).resolve().parent.parent
HYP = ROOT / "data" / "hypothetical"


# ------------------------------------------------------------------ economic EBITDA
def test_bridge_rejects_suspect_and_halves_unevidenced():
    r = qoe.bridge(2.0, [qoe.AddBack(label="owner pay", amount_usd_m=0.3, category="owner_comp", evidence="p4"),
                         qoe.AddBack(label="synergy", amount_usd_m=0.2, category="run_rate_synergy", evidence="CIM"),
                         qoe.AddBack(label="misc", amount_usd_m=0.1, category="other")], operator_salary_usd_m=0.2)
    assert r["seller_adjusted"] == 2.6
    assert r["economic"] == pytest.approx(2.0 + 0.3 + 0.05 - 0.2)
    assert r["gap_pct"] > 10 and r["warnings"]


def test_bridge_warns_without_operator_salary():
    r = qoe.bridge(2.0, [qoe.AddBack(label="owner", amount_usd_m=0.3, category="owner_comp", evidence="p")])
    assert any("operator salary" in w for w in r["warnings"])


# ------------------------------------------------------------------ deal model
def test_attribution_reconciles_and_flags():
    r = dm.run(dm.Deal(entry_ebitda_usd_m=2.5, entry_multiple=6.0))
    assert abs(r["attribution_check"]) < 1e-6
    su = r["sources_uses"]
    assert su["senior_debt"] + su["seller_note"] + su["equity"] == pytest.approx(su["total_uses"])
    lev = dm.run(dm.Deal(entry_ebitda_usd_m=2.5, entry_multiple=6.0, exit_multiple=8.0, ebitda_growth=0.0))
    assert any("Financing story" in f for f in lev["flags"])
    tight = dm.run(dm.Deal(entry_ebitda_usd_m=2.5, entry_multiple=6.0, senior_debt_x=3.3, seller_note_x=0.1,
                           ebitda_growth=0.0, fcf_conversion=0.35, covenant_max_leverage=3.5))
    assert any("debt accretes" in f for f in tight["flags"])
    assert any("Covenant headroom" in f for f in tight["flags"])


def test_bid_ceiling_meets_target_and_is_monotonic():
    d = dm.Deal(entry_ebitda_usd_m=2.5, entry_multiple=6.0, target_irr=0.25)
    ceiling = dm.bid_ceiling(d)
    assert dm.run(dm.Deal(**{**d.__dict__, "entry_multiple": ceiling}))["irr_pct"] >= 25
    assert dm.run(dm.Deal(**{**d.__dict__, "entry_multiple": round(ceiling + 0.2, 2)}))["irr_pct"] < 25
    s = dm.scenarios(d)
    assert s["bear"]["irr_pct"] < s["base"]["irr_pct"] < s["bull"]["irr_pct"]


# ------------------------------------------------------------------ debt capacity + SBA
def test_debt_capacity_math_and_status():
    r = dc.capacity(2.6, 0.35, 0.15, asking_price_usd_m=14.0)
    assert r["cash_available_usd_m"] == pytest.approx(2.1)
    assert r["status"] == "Not financeable at these terms" and r["coverage_at_ask"] < 1.25
    assert r["supported_price_usd_m"] * (0.7 * dc.annuity_factor(0.105, 10) + 0.1 * dc.annuity_factor(0.06, 5)) \
        == pytest.approx(2.1 / 1.25, rel=1e-3)


def test_sba_only_in_us_and_never_assumed():
    assert dc.capacity(2.6, 0.35, 0.15, country="CL")["sba_7a"]["applicable"] is False
    us = dc.capacity(0.9, 0.15, 0.05, asking_price_usd_m=3.2, bank_share=0.85, seller_note_share=0.10)["sba_7a"]
    assert any("NOT confirmed" in w for w in us["warnings"])
    assert any("Quality of Earnings" in w for w in us["warnings"])
    assert any("Equity injection" in w for w in us["warnings"])
    with pytest.raises(ValueError):
        dc.capacity(2.0, None, 0.1)


# ------------------------------------------------------------------ benchmarks, diligence, investors
def test_benchmark_never_imputes():
    assert benchmarks.position("distribution", 30, 7.0)["position"] == "p50-p75"
    assert benchmarks.position("software", 12, 20.0)["position"].startswith("above p75")
    assert benchmarks.position("b2b_services", 15, 6)["benchmark"] is None
    assert "no EV/EBITDA benchmark" in benchmarks.position("testing_inspection", 16.8, 6.0)["position"]


def test_citation_must_match_source():
    src = "Page 2. The largest customer is 14% of revenue.\nAccreditation is held by the company."
    assert diligence.verify_citation(src, "largest customer is 14%  of revenue")
    ok = diligence.red_flag("x", "commercial", "manageable", "teaser", "2", "largest customer is 14% of revenue", src)
    assert ok["citation_verified"]
    with pytest.raises(ValueError, match="Citation not found"):
        diligence.red_flag("x", "commercial", "significant", "teaser", "2", "largest customer is 4% of revenue", src)
    items = diligence.checklist("testing_inspection")
    assert any(i["workstream"] == "owner_transition" for i in items) and any(i["workstream"] == "sector" for i in items)


def test_investor_shortlist_scores_relationship_and_unknown_ticket():
    invs = investors.load_csv(HYP / "investors.csv")
    r = investors.shortlist(invs, investors.Brief(sector="b2b_services", country="US", equity_gap_usd_m=6.0))
    top = r["shortlist"][0]
    assert top["score_1_5"] == 5 and "existing relationship" in top["why"]
    unknown = next(x for x in r["shortlist"] if "Unknown Ticket" in x["name"])
    assert "ticket unknown (no points)" in unknown["why"]


# ------------------------------------------------------------------ proof run (cycle) on hypothetical data
@pytest.fixture
def proof(tmp_path, monkeypatch):
    from succed import voice
    from succed.service import Service
    monkeypatch.setattr(voice, "VOICE_DIR", tmp_path / "voice")
    svc = Service(tmp_path / "p.db")
    s = json.loads((HYP / "searcher.json").read_text(encoding="utf-8"))
    svc.score_searcher(s["assessment"], s["investor_id"], s["funded_on"])
    svc.save_thesis(s["thesis"])
    svc.save_voice_profile("s-101", (HYP / "voice_profile_s-101.md").read_text(encoding="utf-8"))
    return svc, tmp_path


def test_cycle_on_hypothetical_data(proof):
    svc, tmp = proof
    r = Cycle(svc, "s-101", "2026-12-07", auto=True, runs_dir=tmp / "runs").run(
        str(HYP / "companies.csv"), str(HYP / "contacts.json"), str(HYP / "copy.json"), letters_for=["h-01"])
    st = r["state"]
    assert st["halted_at"] == "G4" and "Nothing has been sent" in st["halt_reason"]
    d = Path(r["dir"])
    screen = json.loads((d / "phase-2-screen.json").read_text())
    expect = {"h-01": "Pass", "h-05": "Fail", "h-06": "Fail", "h-07": "Flag", "h-08": "Fail", "h-09": "Fail", "h-16": "Flag"}
    assert {k: screen[k]["status"] for k in expect} == expect
    assert "h-15" not in screen                                     # duplicate domain of h-01, reported
    p1 = next(p for p in st["phases"] if p["phase"] == "P1_ingest")
    assert p1["duplicates_in_file_by_domain"] == ["h-15"]
    m = json.loads((d / "phase-3-match.json").read_text())
    intro = {x["company_id"] for x in m["introduce"]}
    assert {"h-01", "h-02", "h-03", "h-04"} <= intro
    assert not intro & {"h-05", "h-06", "h-07", "h-08", "h-09", "h-10", "h-11", "h-16", "h-17"}
    c = json.loads((d / "phase-4-contacts.json").read_text())
    ch = {x["company_id"]: x["recommended_channel"] for x in c["reports"]}
    assert ch == {"h-01": "email", "h-02": "email", "h-03": "linkedin-only", "h-04": "letter-only",
                  "h-12": "none", "h-13": "email", "h-14": "email"}
    assert c["gate"]["passed"] and c["gate"]["counts"]["undeliverable"] == 0
    seqs = {x["contact_id"]: x for x in json.loads((d / "phase-7-sequences.json").read_text())}
    assert [s["kind"] for s in seqs["k-01"]["steps"]] == ["owner_outreach", "linkedin_note", "email_followup",
                                                         "email_followup", "letter"]
    assert seqs["k-14"]["blocked"] == "copy failed checks"
    assert "no usable channel" in seqs["k-12"]["blocked"]
    assert all(x["status"] == "pending_approval" for x in svc.list_drafts())


def test_cycle_halts_on_budget_breach_and_on_missing_approval(proof, monkeypatch):
    svc, tmp = proof
    r = Cycle(svc, "s-101", "2026-12-07", auto=False, runs_dir=tmp / "r1").run(str(HYP / "companies.csv"))
    assert r["state"]["halted_at"] == "G1"
    monkeypatch.setattr(budgets, "caps", lambda overrides=None: {**budgets.config.load("budgets")["caps"],
                                                                  "company_rows": 5})
    r = Cycle(svc, "s-101", "2026-12-08", auto=True, runs_dir=tmp / "r2").run(str(HYP / "companies.csv"))
    assert r["state"]["halted_at"] == "G1" and "OVER_CAP" in r["state"]["halt_reason"]
    assert (Path(r["dir"]) / "auto-halts.log").exists()


# ------------------------------------------------------------------ repo consistency (guards against lost dotfiles)
def test_claude_code_layer_is_present_and_consistent():
    import asyncio
    from succed import mcp_server
    tools = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert (ROOT / ".mcp.json").exists() and (ROOT / ".claude" / "settings.json").exists()
    agents = list((ROOT / ".claude" / "agents").glob("*.md"))
    assert len(agents) == 8
    referenced = set()
    for f in agents + [ROOT / ".claude" / "settings.json"]:
        referenced |= set(re.findall(r"mcp__succed__([a-z_]+)", f.read_text(encoding="utf-8")))
    assert referenced <= tools, f"unknown tools referenced: {referenced - tools}"
    assert "approve_draft" not in tools
    commands = {p.stem for p in (ROOT / ".claude" / "commands").glob("*.md")}
    for doc in ("CLAUDE.md", "README.md"):
        for cmd in re.findall(r"`/([a-z-]+)", (ROOT / doc).read_text(encoding="utf-8")):
            assert cmd in commands, f"{doc} mentions /{cmd} but no command file exists"
    assert (ROOT / "THIRD_PARTY_NOTICES.md").exists()
