"""Human-in-the-loop queue for anything that leaves the platform.

Agents may only CREATE drafts. Nothing in this package sends email/LinkedIn/WhatsApp. A draft becomes
exportable only after a named human approves it. Volume caps protect owners from spam.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .clock import utcnow
from .store import Store

# owner-facing kinds share the exclusivity window and the weekly cap
OWNER_KINDS = {"owner_outreach", "email_followup", "linkedin_note", "letter"}
KINDS = OWNER_KINDS | {"loi", "ic_memo", "investor_update", "intro"}
MAX_OWNER_OUTREACH_PER_SEARCHER_PER_WEEK = 40      # distinct companies first contacted per week
FORBIDDEN_PHRASES = ["guaranteed", "garantizado", "risk-free", "sin riesgo", "we will pay", "pagaremos"]


class OutreachPolicyError(ValueError):
    pass


def create_draft(store: Store, kind: str, searcher_id: str, company_id: str, body: str,
                 contact_id: str = "", channel: str = "", send_day: int | None = None) -> int:
    if kind not in KINDS:
        raise OutreachPolicyError(f"Unknown draft kind {kind}")
    low = body.lower()
    hits = [p for p in FORBIDDEN_PHRASES if p in low]
    if hits:
        raise OutreachPolicyError(f"Draft contains prohibited claims: {hits}")
    if kind in OWNER_KINDS:
        week_ago = (utcnow() - timedelta(days=7)).isoformat()
        kinds = tuple(sorted(OWNER_KINDS))
        marks = ",".join("?" * len(kinds))
        with store.conn() as c:
            new_company = not c.execute(
                f"SELECT 1 FROM drafts WHERE kind IN ({marks}) AND searcher_id=? AND company_id=? LIMIT 1",
                (*kinds, searcher_id, company_id)).fetchone()
            n = c.execute(f"SELECT COUNT(DISTINCT company_id) FROM drafts WHERE kind IN ({marks}) AND searcher_id=? "
                          "AND created_at>=?", (*kinds, searcher_id, week_ago)).fetchone()[0]
            dup = c.execute(f"SELECT COUNT(*) FROM drafts WHERE kind IN ({marks}) AND company_id=? AND status!='rejected' "
                            "AND searcher_id!=? AND created_at>=?", (*kinds, company_id, searcher_id,
                            (utcnow() - timedelta(days=21)).isoformat())).fetchone()[0]
        if new_company and n >= MAX_OWNER_OUTREACH_PER_SEARCHER_PER_WEEK:
            raise OutreachPolicyError("Weekly owner-outreach cap reached for this searcher")
        if dup:
            raise OutreachPolicyError("Another searcher holds the 21-day exclusivity window on this owner")
    with store.conn() as c:
        cur = c.execute("INSERT INTO drafts (kind,searcher_id,company_id,body,status,created_at,contact_id,channel,send_day) "
                        "VALUES (?,?,?,?,?,?,?,?,?)",
                        (kind, searcher_id, company_id, body, "pending_approval", utcnow().isoformat(),
                         contact_id, channel, send_day))
        return int(cur.lastrowid)


def approve(store: Store, draft_id: int, approver: str, note: str = "") -> None:
    if not approver or approver.lower() in {"agent", "claude", "ai", "system"}:
        raise OutreachPolicyError("Approval must come from a named human")
    with store.conn() as c:
        r = c.execute("SELECT status, kind FROM drafts WHERE id=?", (draft_id,)).fetchone()
        if not r:
            raise OutreachPolicyError("Draft not found")
        if r["status"] != "pending_approval":
            raise OutreachPolicyError(f"Draft is {r['status']}")
        if r["kind"] == "letter":
            # real postage: the approved-letter total must fit the LIVE cap (ships at 0 in config/budgets.yaml)
            from . import budgets
            n = c.execute("SELECT COUNT(*) FROM drafts WHERE kind='letter' AND status='approved'").fetchone()[0]
            budgets.check("letters_live_usd", (n + 1) * budgets.unit_cost("letter"))
        c.execute("UPDATE drafts SET status='approved', approved_by=?, approved_at=?, note=? WHERE id=?",
                  (approver, utcnow().isoformat(), note, draft_id))


def reject(store: Store, draft_id: int, approver: str, note: str) -> None:
    with store.conn() as c:
        c.execute("UPDATE drafts SET status='rejected', approved_by=?, approved_at=?, note=? WHERE id=?",
                  (approver, utcnow().isoformat(), note, draft_id))


def export_approved(store: Store) -> list[dict]:
    """Approved drafts, ready for a human to send from their own mailbox/CRM."""
    return store.drafts("approved")
