"""Thin service layer shared by the MCP server and the CLI. Returns plain JSON-able dicts."""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Optional

from . import calibration, documents, ingest, outreach, pipeline, returns, screening, thesis as thesis_mod
from .models import CompanyProfile, SearcherAssessment, Thesis
from .scoring import rank_matches, score_company, score_fit, score_searcher
from .store import Store


class _CoreService:
    """v0.1 layers: searcher selection, origination, screening, matching, execution, learning."""

    def __init__(self, db: Optional[str | Path] = None):
        self.store = Store(db) if db else Store()

    # ---------------- Layer 0: searcher selection
    def score_searcher(self, assessment: dict, investor_id: str = "", funded_on: Optional[str] = None) -> dict:
        a = SearcherAssessment.model_validate(assessment)
        r = score_searcher(a)
        self.store.upsert_searcher(a, investor_id, date.fromisoformat(funded_on) if funded_on else None)
        self.store.save_score(r)
        return r.model_dump(mode="json")

    def record_partner_decision(self, subject_id: str, kind: str, decision: str, by_whom: str, reason: str) -> dict:
        s = self.store.latest_score(subject_id, kind)
        self.store.record_decision(subject_id, kind, decision, by_whom, reason, s.score if s else None)
        return {"ok": True, "model_score": s.score if s else None}

    def save_thesis(self, thesis: dict) -> dict:
        t = Thesis.model_validate(thesis)
        self.store.upsert_thesis(t)
        return {"ok": True, "thesis_id": t.thesis_id}

    def size_thesis(self, thesis: dict, scale_factor: float = 1.0) -> dict:
        t = Thesis.model_validate(thesis)
        return thesis_mod.size_universe(t, self.store.companies(), scale_factor)

    # ---------------- Layer 1: origination
    def import_companies(self, path: str) -> dict:
        cos = ingest.dedupe(ingest.load_any(path))
        for c in cos:
            self.store.upsert_company(c)
        return {"imported": len(cos), "ids": [c.company_id for c in cos]}

    def upsert_company(self, company: dict) -> dict:
        c = CompanyProfile.model_validate(company)
        self.store.upsert_company(c)
        return {"ok": True, "company_id": c.company_id}

    # ---------------- Layer 2: screening
    def score_company(self, company_id: str) -> dict:
        c = self.store.company(company_id)
        if not c:
            return {"error": f"company {company_id} not found"}
        r = score_company(c)
        self.store.save_score(r)
        return r.model_dump(mode="json")

    def score_all_companies(self) -> list[dict]:
        out = []
        for c in self.store.companies():
            r = score_company(c)
            self.store.save_score(r)
            out.append({"company_id": c.company_id, "alias": c.alias, "score": r.score,
                        "ci": r.confidence_halfwidth, "band": r.band, "knockouts": r.knockouts})
        return sorted(out, key=lambda x: -x["score"])

    # ---------------- Layer 3: matching
    def match(self, searcher_id: str, top_n: int = 10, similarities: Optional[dict[str, float]] = None) -> dict:
        s = self.store.searcher(searcher_id)
        if not s:
            return {"error": f"searcher {searcher_id} not found"}
        th = self.store.thesis_for(searcher_id)
        if not th:
            return {"error": "no thesis saved for this searcher"}
        ss = self.store.latest_score(searcher_id, "searcher") or score_searcher(s)
        results = []
        for c in self.store.companies():
            cs = self.store.latest_score(c.company_id, "company") or score_company(c)
            scr = screening.screen(c, th, self.store.contacts(c.company_id))
            self.store.save_screen(c.company_id, scr.status, scr.model_dump_json())
            block = screening.blocks_introduction(scr)
            f = score_fit(s, ss, th, c, cs, (similarities or {}).get(c.company_id),
                          screen_block=block, screen_failed=scr.status == screening.FAIL)
            self.store.save_score(f)
            results.append(f)
        ranked = rank_matches(results)
        gated = [r for r in results if r.band == "gated_out"]
        return {
            "searcher_id": searcher_id, "searcher_score": ss.score,
            "introduce": [{"company_id": r.subject_id.split("::")[1], "fit": r.score,
                           "reasons": r.reasons} for r in ranked[:top_n]],
            "hold": [{"company_id": r.subject_id.split("::")[1], "why": r.warnings} for r in results if r.band == "hold"],
            "gated_out_count": len(gated),
        }

    # ---------------- Layer 4: execution
    def draft(self, kind: str, searcher_id: str, company_id: str, body: str) -> dict:
        return {"draft_id": outreach.create_draft(self.store, kind, searcher_id, company_id, body),
                "status": "pending_approval"}

    def approve_draft(self, draft_id: int, approver: str, note: str = "") -> dict:
        outreach.approve(self.store, draft_id, approver, note)
        return {"ok": True}

    def list_drafts(self, status: Optional[str] = None) -> list[dict]:
        return self.store.drafts(status)

    def loi(self, company_id: str, buyer_entity: str, ev_usd_m: float, **kw: Any) -> dict:
        c = self.store.company(company_id)
        if not c:
            return {"error": "company not found"}
        return {"markdown": documents.loi_draft(c, buyer_entity, ev_usd_m, **kw)}

    def ic_memo(self, searcher_id: str, company_id: str, **kw: Any) -> dict:
        c = self.store.company(company_id)
        s = self.store.searcher(searcher_id)
        if not c or not s:
            return {"error": "searcher or company not found"}
        cs = self.store.latest_score(company_id, "company") or score_company(c)
        fit = self.store.latest_score(f"{searcher_id}::{company_id}", "fit")
        case = returns.case_from_dict(kw.pop("case", {})) if kw.get("case") else None
        return {"markdown": documents.ic_memo(c, cs, fit, s.name, case, **kw)}

    def advance(self, searcher_id: str, company_id: str, stage: str, on: Optional[str] = None,
                reason: str = "", entry_ev_ebitda: Optional[float] = None) -> dict:
        pipeline.advance(self.store, searcher_id, company_id, stage, date.fromisoformat(on) if on else date.today(),
                         reason, entry_ev_ebitda)
        return {"ok": True}

    # ---------------- Layer 5: learning & reporting
    def scorecard(self, as_of: Optional[str] = None, investor_id: Optional[str] = None) -> dict:
        return pipeline.scorecard(self.store, date.fromisoformat(as_of) if as_of else None, investor_id)

    def record_outcome(self, subject_id: str, kind: str, outcome: bool) -> dict:
        s = self.store.latest_score(subject_id, kind)
        feats = {d.name: (d.raw or 0.0) for d in s.dimensions} if s else {}
        self.store.record_outcome(subject_id, kind, outcome, feats)
        return {"ok": True, "features_recorded": list(feats)}

    def calibrate(self, kind: str = "searcher") -> dict:
        rows = [{"features": __import__("json").loads(r["features"]), "outcome": r["outcome"]}
                for r in self.store.outcomes(kind)]
        cfg = "scoring/searcher_v1" if kind == "searcher" else "scoring/company_v1"
        return calibration.calibrate(rows, kind, cfg)

    def returns_levers(self, base: Optional[dict] = None, target: Optional[dict] = None) -> list[dict]:
        b = returns.case_from_dict(base or {})
        return returns.lever_table(b, target or returns.SUCCED_TARGET)


# ============================================================ v0.2 additions
from . import (benchmarks as _bench, debt_capacity as _debt, deal_model as _deal, deliverability as _deliv,  # noqa: E402
               diligence as _dd, investors as _inv, outreach_rank as _rank, qoe as _qoe, sequence as _seq,
               voice as _voice)
from .copy_check import OutreachCopy as _Copy, check as _check_copy  # noqa: E402
from .models import Contact as _Contact  # noqa: E402


class _OutreachFinanceMixin:
    """v0.2: outreach discipline (screen, contacts, deliverability, voice, sequences, cycle) and deal finance
    (economic EBITDA, deal returns, debt capacity, benchmarks, diligence, co-investors)."""

    def screen_company(self, company_id: str) -> dict:
        c = self.store.company(company_id)
        if not c:
            return {"error": "company not found"}
        r = screening.screen(c, None, self.store.contacts(company_id))
        self.store.save_screen(company_id, r.status, r.model_dump_json())
        return r.model_dump()

    def add_contacts(self, contacts: list[dict]) -> dict:
        for raw in contacts:
            self.store.upsert_contact(_Contact.model_validate(raw))
        return {"ok": True, "added": len(contacts)}

    def check_contacts(self, company_ids: Optional[list[str]] = None, strict: bool = False) -> dict:
        cos = {c.company_id: c for c in self.store.companies()}
        cts = [ct for ct in self.store.contacts() if not company_ids or ct.company_id in company_ids]
        routed, reports = _deliv.route_contacts(cts, cos)
        for ct in routed:
            self.store.upsert_contact(ct)
        return {"reports": reports, "gate": _deliv.gate(routed, strict=strict)}

    def save_voice_profile(self, searcher_id: str, profile_md: str) -> dict:
        return _voice.save(searcher_id, profile_md)

    def validate_copy(self, copy: dict, searcher_id: str = "") -> dict:
        cp = _Copy.model_validate(copy)
        ct = next((c for c in self.store.contacts() if c.contact_id == cp.contact_id), None)
        co = self.store.company(cp.company_id)
        wr = _voice.word_range(_voice.load(searcher_id)[0]) if searcher_id else None
        return _check_copy(cp, (ct.recommended_channel if ct else "") or "email", co.country if co else "", wr)

    def queue_sequence(self, searcher_id: str, contact_id: str, copy: dict, letter: bool = False) -> dict:
        ct = next((c for c in self.store.contacts() if c.contact_id == contact_id), None)
        if not ct:
            return {"error": "contact not found"}
        if not ct.recommended_channel:
            return {"error": "run check_contacts first: the channel comes from the deliverability checks"}
        if ct.recommended_channel == "email" and not _deliv.gate([ct])["passed"]:
            return {"error": "deliverability gate failed for this contact"}
        co = self.store.company(ct.company_id)
        wr = _voice.word_range(_voice.load(searcher_id)[0])
        seq = _seq.plan(ct, _Copy.model_validate(copy), co.alias, co.country, letter, wr)
        if seq["blocked"]:
            return seq
        seq["draft_ids"] = _seq.queue(self.store, searcher_id, ct, seq)
        return seq

    def rank_outreach(self, company_ids: list[str]) -> dict:
        cos = [c for c in self.store.companies() if c.company_id in company_ids]
        scr = {c.company_id: screening.screen(c, None, self.store.contacts(c.company_id)) for c in cos}
        return _rank.rank(cos, scr)

    def economic_ebitda(self, reported_ebitda: float, add_backs: list[dict],
                        operator_salary_usd_m: Optional[float] = None) -> dict:
        return _qoe.bridge(reported_ebitda, [_qoe.AddBack.model_validate(a) for a in add_backs], operator_salary_usd_m)

    def deal_returns(self, deal: dict, entries: Optional[list[float]] = None, exits: Optional[list[float]] = None) -> dict:
        d = _deal.Deal(**deal)
        base = d.entry_multiple
        entries = entries or [round(base - 1, 1), base, round(base + 1, 1)]
        exits = exits or [round(base - 1, 1), base, round(base + 1, 1)]
        return {"base": _deal.run(d), "scenarios": _deal.scenarios(d), "sensitivity": _deal.sensitivity(d, entries, exits),
                "bid_ceiling_multiple": _deal.bid_ceiling(d), "target_irr": d.target_irr}

    def debt_capacity(self, **kw) -> dict:
        return _debt.capacity(**kw)

    def benchmark_multiple(self, sector: str, ev_usd_m: float, entry_multiple: float) -> dict:
        return _bench.position(sector, ev_usd_m, entry_multiple)

    def diligence_checklist(self, sector: str) -> list[dict]:
        return _dd.checklist(sector)

    def investor_shortlist(self, path: str, brief: dict, top: int = 20) -> dict:
        return _inv.shortlist(_inv.load_csv(path), _inv.Brief.model_validate(brief), top)

    def run_cycle(self, searcher_id: str, companies_path: Optional[str] = None, contacts_path: Optional[str] = None,
                  copy_path: Optional[str] = None, as_of: Optional[str] = None, auto: bool = False,
                  approvals: Optional[dict] = None, letters_for: Optional[list[str]] = None) -> dict:
        from .cycle import Cycle
        r = Cycle(self, searcher_id, as_of, auto, approvals).run(companies_path, contacts_path, copy_path, letters_for)
        return {"state": r["state"], "dir": r["dir"]}



class Service(_CoreService, _OutreachFinanceMixin):
    """Shared by the MCP server, the CLI and the cycle runner. Returns JSON-able dicts."""
