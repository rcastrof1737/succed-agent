"""Run one outreach cycle for a searcher, end to end, with approval gates. Nothing is ever sent.

Gate design adapted from run-cycle in nicogoldberg1-rgb/opensourcing-release (MIT):
- G1 data pull and G2 contact pull/verification spend money: approved by a human, or under
  `auto` only while inside the budget caps (a breach halts the cycle, it never spends past a cap).
- G3.5 copy checks and G3.7 the deliverability gate are deterministic and block.
- G4 (sending) ALWAYS halts: the cycle's finish line is a set of drafts pending human approval.
State and every phase output are written to runs/cycle-<searcher>-<date>/ so a run is auditable
and resumable, with a funnel summary of what came in, what dropped, and why.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Optional

from . import budgets, deliverability, ingest, outreach_rank, screening, sequence, voice
from .copy_check import OutreachCopy
from .models import Contact
from .scoring import score_company
from .service import Service

ROOT = Path(__file__).resolve().parent.parent


class Halt(Exception):
    pass


class Cycle:
    def __init__(self, svc: Service, searcher_id: str, as_of: Optional[str] = None, auto: bool = False,
                 approvals: Optional[dict[str, bool]] = None, runs_dir: Optional[Path] = None):
        self.svc, self.sid, self.auto = svc, searcher_id, auto
        self.as_of = as_of or date.today().isoformat()
        self.approvals = approvals or {}
        self.cycle_id = f"{searcher_id}-{self.as_of}"
        self.dir = (runs_dir or ROOT / "runs") / f"cycle-{searcher_id}-{self.as_of}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state = {"cycle_id": self.cycle_id, "searcher_id": searcher_id, "as_of": self.as_of,
                      "auto": auto, "phases": [], "halted_at": None, "halt_reason": None}

    # ------------------------------------------------------------------ helpers
    def _write(self, name: str, data) -> None:
        (self.dir / name).write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    def _log(self, name: str, entry: dict) -> None:
        with open(self.dir / name, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _gate(self, gate: str, resource: Optional[str], amount: float, question: str) -> None:
        if resource:
            try:
                budgets.check(resource, self.svc.store.spent(self.cycle_id, resource) + amount)
            except budgets.OverCap as e:
                self._log("auto-halts.log", {"gate": gate, "reason": str(e)})
                raise Halt(f"{gate}: {e}")
        if self.auto:
            self._log("auto-approvals.log", {"gate": gate, "resource": resource, "amount": amount})
            return
        if not self.approvals.get(gate):
            raise Halt(f"{gate} needs approval: {question}")

    # ------------------------------------------------------------------ run
    def run(self, companies_path: Optional[str] = None, contacts_path: Optional[str] = None,
            copy_path: Optional[str] = None, letters_for: Optional[list[str]] = None) -> dict:
        try:
            self._run(companies_path, contacts_path, copy_path, letters_for or [])
        except Halt as h:
            m = re.match(r"(G[\d.]+|P\d+)", str(h))
            self.state["halted_at"] = m.group(1) if m else str(h).split(":")[0]
            self.state["halt_reason"] = str(h)
        self._write("state.json", self.state)
        summary = self._summary()
        (self.dir / "summary.md").write_text(summary, encoding="utf-8")
        return {"state": self.state, "dir": str(self.dir), "summary_md": summary}

    def _run(self, companies_path, contacts_path, copy_path, letters_for) -> None:
        st, s = self.svc.store, self.state
        searcher = st.searcher(self.sid)
        thesis = st.thesis_for(self.sid)
        if not searcher or not thesis:
            raise Halt("P0: searcher or thesis not found")

        # G1 + P1: ingest
        if companies_path:
            raw_rows = ingest.load_any(companies_path)
            cos = ingest.dedupe(raw_rows)
            dropped = sorted({c.company_id for c in raw_rows} - {c.company_id for c in cos})
            dup = ingest.flag_known(cos, st.companies())
            self._gate("G1", "company_rows", len(cos), f"import {len(cos)} company rows?")
            st.record_spend(self.cycle_id, "company_rows", len(cos))
            for c in cos:
                st.upsert_company(c)
            s["phases"].append({"phase": "P1_ingest", "rows_in_file": len(raw_rows), "rows": len(cos),
                                "duplicates_in_file_by_domain": dropped, "already_known_by_domain": dup})
        if contacts_path:
            for raw in json.loads(Path(contacts_path).read_text(encoding="utf-8")):
                st.upsert_contact(Contact.model_validate(raw))
        companies = {c.company_id: c for c in st.companies()}

        # P2: screen (business fit, acquisition, institutional capital, owner)
        screens = {cid: screening.screen(c, thesis, st.contacts(cid)) for cid, c in companies.items()}
        self._write("phase-2-screen.json", {k: v.model_dump() for k, v in screens.items()})
        s["phases"].append({"phase": "P2_screen", **Counter(v.status for v in screens.values())})

        # P3: score + match (screen-aware)
        for c in companies.values():
            st.save_score(score_company(c))
        m = self.svc.match(self.sid, top_n=50)
        self._write("phase-3-match.json", m)
        intro_ids = [x["company_id"] for x in m.get("introduce", [])]
        s["phases"].append({"phase": "P3_match", "introduce": len(intro_ids), "hold": len(m.get("hold", [])),
                            "gated_out": m.get("gated_out_count", 0)})

        # G2 + P4: contacts for introduced companies, routing and the deliverability gate
        contacts = [ct for cid in intro_ids for ct in st.contacts(cid)]
        n_verif = sum(1 for ct in contacts if ct.email)
        self._gate("G2", "contact_lookups", len(contacts), f"use {len(contacts)} owner contacts?")
        budgets.check("email_verifications", st.spent(self.cycle_id, "email_verifications") + n_verif)
        budgets.check("contacts_halt_above", len(contacts))
        st.record_spend(self.cycle_id, "contact_lookups", len(contacts))
        st.record_spend(self.cycle_id, "email_verifications", n_verif)
        routed, reports = deliverability.route_contacts(contacts, companies)
        gate = deliverability.gate(routed)
        self._write("phase-4-contacts.json", {"reports": reports, "gate": gate})
        s["phases"].append({"phase": "P4_contacts", "contacts": len(routed),
                            "channels": dict(Counter(r["recommended_channel"] for r in reports)),
                            "deliverability_gate_passed": gate["passed"],
                            "projected_bounce_rate": gate["projected_bounce_rate"]})
        if not gate["passed"]:
            raise Halt("G3.7: deliverability gate failed: " + "; ".join(v["rule"] for v in gate["violations"]))

        # P5: copy checks (G3.5) with the searcher's own voice range
        profile, source = voice.load(self.sid)
        wr = voice.word_range(profile)
        copies = {}
        if copy_path:
            copies = {c["contact_id"]: OutreachCopy.model_validate(c)
                      for c in json.loads(Path(copy_path).read_text(encoding="utf-8"))}

        # P6: rank before paid touches (score only: a human picks the cutoff)
        intro_cos = [companies[cid] for cid in intro_ids]
        rk = outreach_rank.rank(intro_cos, screens)
        self._write("phase-6-rank.json", rk)

        # P7: plan + queue sequences as drafts
        plans, queued, blocked = [], 0, Counter()
        for ct in routed:
            co = companies[ct.company_id]
            cp = copies.get(ct.contact_id)
            if (ct.recommended_channel or "none") == "none":
                why = "no usable channel (wrong person, unverified email, no personal LinkedIn or address)"
                blocked[why] += 1
                plans.append({"contact_id": ct.contact_id, "blocked": why})
                continue
            if cp is None:
                blocked["no copy written"] += 1
                plans.append({"contact_id": ct.contact_id, "blocked": "no copy written"})
                continue
            seq = sequence.plan(ct, cp, co.alias, co.country, ct.company_id in letters_for, wr)
            if seq["blocked"]:
                blocked[seq["blocked"]] += 1
            else:
                try:
                    seq["draft_ids"] = sequence.queue(st, self.sid, ct, seq)
                    queued += len(seq["draft_ids"])
                except Exception as e:                       # exclusivity window, weekly cap
                    seq["blocked"] = str(e)
                    blocked[str(e)] += 1
            plans.append(seq)
        self._write("phase-7-sequences.json", plans)
        s["phases"].append({"phase": "P7_sequences", "drafts_queued": queued, "blocked": dict(blocked),
                            "voice_profile": source})
        raise Halt("G4: drafts are pending human approval (`succed drafts`, `succed approve <id> --by <name>`). "
                   "Nothing has been sent.")

    def _summary(self) -> str:
        s = self.state
        lines = [f"# Outreach cycle {s['cycle_id']}", "",
                 f"Mode: {'auto' if s['auto'] else 'interactive'} · Halted at: {s['halted_at']}",
                 f"Reason: {s['halt_reason']}", "", "## Funnel", ""]
        for p in s["phases"]:
            lines.append("- " + p["phase"] + ": " + ", ".join(f"{k}={v}" for k, v in p.items() if k != "phase"))
        lines += ["", "## Spend this cycle", ""]
        for r in ("company_rows", "contact_lookups", "email_verifications", "letters_live_usd"):
            lines.append(f"- {r}: {self.svc.store.spent(self.cycle_id, r):g} (cap {budgets.caps()[r]})")
        lines += ["", "Files: state.json, phase-2-screen.json, phase-3-match.json, phase-4-contacts.json, "
                  "phase-6-rank.json, phase-7-sequences.json, auto-approvals.log, auto-halts.log"]
        return "\n".join(lines) + "\n"
