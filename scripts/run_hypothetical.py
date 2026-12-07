"""Proof run on HYPOTHETICAL data: full gated cycle + finance tools, written to docs/proof-run/.

    python scripts/run_hypothetical.py            # writes docs/proof-run/README.md and run artifacts

Starts from an empty database every time, so the result is reproducible.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HYP = ROOT / "data" / "hypothetical"
OUT = ROOT / "docs" / "proof-run"
TMP = Path(tempfile.mkdtemp(prefix="succed-proof-"))
os.environ["SUCCED_VOICE_DIR"] = str(TMP / "voice")
sys.path.insert(0, str(ROOT))

from succed import budgets, outreach  # noqa: E402
from succed.cycle import Cycle  # noqa: E402
from succed.service import Service  # noqa: E402

AS_OF = "2026-12-07"


def md_table(rows: list[dict], cols: list[str]) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(str(r.get(c, "")).replace("|", "/") for c in cols) + " |")
    return "\n".join(out)


def main() -> dict:
    svc = Service(TMP / "proof.db")
    s = json.loads((HYP / "searcher.json").read_text(encoding="utf-8"))
    ss = svc.score_searcher(s["assessment"], s["investor_id"], s["funded_on"])
    svc.save_thesis(s["thesis"])
    vp = svc.save_voice_profile("s-101", (HYP / "voice_profile_s-101.md").read_text(encoding="utf-8"))

    cyc = Cycle(svc, "s-101", AS_OF, auto=True, runs_dir=TMP / "runs")
    res = cyc.run(str(HYP / "companies.csv"), str(HYP / "contacts.json"), str(HYP / "copy.json"),
                  letters_for=["h-01"])
    d = Path(res["dir"])
    screen = json.loads((d / "phase-2-screen.json").read_text())
    match = json.loads((d / "phase-3-match.json").read_text())
    contacts = json.loads((d / "phase-4-contacts.json").read_text())
    seqs = json.loads((d / "phase-7-sequences.json").read_text())
    intro = {x["company_id"]: x["fit"] for x in match["introduce"]}
    holds = {x["company_id"]: "; ".join(x["why"]) for x in match["hold"]}
    by_contact = {r["company_id"]: r for r in contacts["reports"]}
    seq_by_company = {}
    for q in seqs:
        cid = next((r["company_id"] for r in contacts["reports"] if r["contact_id"] == q["contact_id"]), None)
        seq_by_company[cid] = q

    rows = []
    for cid in sorted(screen):
        sc = screen[cid]
        cs = svc.store.latest_score(cid, "company")
        fit = svc.store.latest_score(f"s-101::{cid}", "fit")
        rep = by_contact.get(cid, {})
        q = seq_by_company.get(cid, {})
        outcome = ("introduced" if cid in intro else "held" if cid in holds else "gated out")
        rows.append({"company": cid, "screen": sc["status"], "company score": cs.score if cs else "",
                     "match": outcome + (f" (fit {intro[cid]})" if cid in intro else ""),
                     "why": "; ".join(sc["reasons"][:1]) if sc["status"] != "Pass" else
                            (holds.get(cid) or "; ".join(fit.knockouts) if fit and outcome != "introduced" else ""),
                     "channel": rep.get("recommended_channel", ""),
                     "drafts": len(q.get("draft_ids", [])) if q else "",
                     "blocked": (q.get("blocked") or "") if q else ""})

    # Human-approval controls
    controls = []
    pending = svc.list_drafts("pending_approval")
    email = next(x for x in pending if x["kind"] == "owner_outreach")
    try:
        svc.approve_draft(email["id"], "claude")
        controls.append(("Agent tries to approve a draft", "ALLOWED (bug)"))
    except outreach.OutreachPolicyError as e:
        controls.append(("Agent tries to approve a draft", f"refused: {e}"))
    svc.approve_draft(email["id"], "Partner (hypothetical)")
    controls.append(("Named partner approves Email 1 for h-01", "approved"))
    letter = next((x for x in pending if x["kind"] == "letter"), None)
    if letter:
        try:
            svc.approve_draft(letter["id"], "Partner (hypothetical)")
            controls.append(("Partner approves the letter while postage cap = 0", "ALLOWED (bug)"))
        except budgets.OverCap as e:
            controls.append(("Partner approves the letter while postage cap = 0", f"refused: {e}"))
    try:
        svc.draft("owner_outreach", "s-other", "h-01", "Hola, conversemos.")
        controls.append(("A second searcher drafts to h-01's owner within 21 days", "ALLOWED (bug)"))
    except outreach.OutreachPolicyError as e:
        controls.append(("A second searcher drafts to h-01's owner within 21 days", f"refused: {e}"))

    # Finance on the clean company (h-01)
    ab = json.loads((HYP / "addbacks_h-01.json").read_text())
    qoe = svc.economic_ebitda(ab["reported_ebitda"], ab["add_backs"], ab["operator_salary_usd_m"])
    deal = json.loads((HYP / "deal_h-01.json").read_text())
    deal["entry_ebitda_usd_m"] = qoe["economic"]
    dr = svc.deal_returns(deal)
    # The seller prices on its own adjusted EBITDA; the same dollar price on economic EBITDA is a higher multiple.
    price = round(deal["entry_multiple"] * qoe["seller_adjusted"], 2)
    implied = round(price / qoe["economic"], 2)
    seller_view = svc.deal_returns({**deal, "entry_multiple": implied})
    dc = svc.debt_capacity(ebitda_usd_m=qoe["economic"], operator_salary_usd_m=0.0, maintenance_capex_usd_m=0.40,
                           asking_price_usd_m=16.8, country="US")
    bench = svc.benchmark_multiple("testing_inspection", 16.8, 6.0)
    equity = dr["base"]["sources_uses"]["equity"]
    gap = round(max(0.0, equity - 3.0), 2)          # hypothetical: US$3.0M already committed
    inv = svc.investor_shortlist(str(HYP / "investors.csv"),
                                 {"sector": "b2b_services", "country": "US", "equity_gap_usd_m": gap}, top=6)

    # Write report + artifacts
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "cycle").mkdir(parents=True)
    for f in d.iterdir():
        shutil.copy(f, OUT / "cycle" / f.name)
    rep = [
        "# Proof run on hypothetical data", "",
        f"Generated by `python scripts/run_hypothetical.py` on an empty database, as of {AS_OF}. "
        "Every company, person, email and investor is **fictitious** (`.example` domains). "
        "The full cycle artifacts are in [`cycle/`](cycle/).", "",
        f"**Searcher s-101:** score {ss['score']} ({ss['band']}). **Voice profile:** saved, word range "
        f"{vp['word_range']}. **Cycle:** auto mode, halted at **{res['state']['halted_at']}**: drafts pending human "
        "approval; nothing sent.", "",
        "## What happened to each company", "",
        md_table(rows, ["company", "screen", "company score", "match", "why", "channel", "drafts", "blocked"]), "",
        "## Deliverability gate", "",
        f"Passed: **{contacts['gate']['passed']}** · email-eligible: {contacts['gate']['email_eligible']} · "
        f"projected bounce: {contacts['gate']['projected_bounce_rate']:.1%} (max 5%) · counts: {contacts['gate']['counts']}", "",
        "## Human-approval controls", "",
        md_table([{"test": a, "result": b} for a, b in controls], ["test", "result"]), "",
        "## Funnel (from the cycle's summary.md)", "", (d / "summary.md").read_text(encoding="utf-8"),
        "## Deal finance for h-01 (hypothetical inputs)", "",
        f"**Economic EBITDA bridge:** reported {qoe['reported']} → seller-adjusted {qoe['seller_adjusted']} → "
        f"economic **{qoe['economic']}** (gap {qoe['gap_pct']}%).", "",
        md_table(qoe["rows"], ["label", "category", "claimed", "accepted", "decision", "reason"]), "",
        f"**Returns at 6.0x on economic EBITDA:** IRR {dr['base']['irr_pct']}% · MOIC {dr['base']['moic']}x · "
        f"bid ceiling at 25% IRR: **{dr['bid_ceiling_multiple']}x** · flags: {dr['base']['flags'] or 'none'}. "
        f"If the buyer paid 6.0x the seller's adjusted EBITDA (US${price}M), that is **{implied}x economic EBITDA** "
        f"and the base-case IRR falls to **{seller_view['base']['irr_pct']}%**. That gap is what pricing on the "
        "seller's figure would have hidden.", "",
        "Attribution (US$ M): " + ", ".join(f"{k} {v}" for k, v in dr["base"]["attribution"].items()), "",
        md_table([{"case": k, **v} for k, v in dr["scenarios"].items()],
                 ["case", "growth", "exit_multiple", "irr_pct", "moic", "min_covenant_headroom_pct"]), "",
        f"**Lender view at the US$16.8M ask:** cash for debt {dc['cash_available_usd_m']}, supported price "
        f"US${dc['supported_price_usd_m']}M, coverage {dc.get('coverage_at_ask')} → **{dc.get('status')}**. "
        f"SBA 7(a) notes: {'; '.join(dc['sba_7a']['warnings'])}.", "",
        f"**Benchmark (testing lab, US$16.8M EV, 6.0x):** {bench['position']}"
        + (f"; EV/Revenue context: median {bench['ev_revenue_context']['p50']}x "
           f"(p25 {bench['ev_revenue_context']['p25']}x, p75 {bench['ev_revenue_context']['p75']}x, n={bench['ev_revenue_context']['n']})"
           if bench.get('ev_revenue_context') else "") + ". Source: ExitValue.ai M&A Multiples Index, CC BY 4.0.", "",
        f"**Co-investors for the equity gap (US${gap}M after a hypothetical US$3.0M committed):** "
        f"score-4+ capacity US${inv['max_capacity_of_score_4_plus_usd_m']}M, covers gap if all commit: "
        f"{inv['covers_gap_if_all_commit']}.", "",
        md_table(inv["shortlist"], ["name", "score_1_5", "why"]), "",
    ]
    (OUT / "README.md").write_text("\n".join(rep), encoding="utf-8")
    return {"rows": rows, "controls": controls, "gate": contacts["gate"], "state": res["state"],
            "qoe": qoe, "deal": dr, "debt": dc, "investors": inv}


if __name__ == "__main__":
    r = main()
    print((OUT / "README.md").read_text(encoding="utf-8"))
