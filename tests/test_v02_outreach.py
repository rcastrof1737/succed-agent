"""v0.2 outreach discipline: screen, contacts, deliverability gate, voice, copy, sequence, caps."""
import pytest

from succed import budgets, deliverability as dv, outreach, screening, sequence, voice
from succed.copy_check import OutreachCopy, check
from succed.models import CompanyProfile, Contact, Thesis

TH = Thesis(thesis_id="t", searcher_id="s", sectors=["b2b_services"], geographies=["US", "ES"])


def co(**kw):
    base = dict(company_id="c1", alias="Proyecto X", country="US", sector="b2b_services", source="off_market_agent",
                ownership_verified=True)
    base.update(kw)
    return CompanyProfile(**base)


def ct(**kw):
    base = dict(contact_id="k1", company_id="c1", first_name="Dana", title="Founder & CEO", email="d@x.example",
                email_verification="Deliverable", linkedin_url="https://linkedin.com/in/example", location_country="US")
    base.update(kw)
    return Contact(**base)


# ------------------------------------------------------------------ screening
@pytest.mark.parametrize("kw,status,needle", [
    ({}, "Pass", None),
    ({"acquired": True}, "Fail", "Acquired"),
    ({"last_deal_type": "merger"}, "Fail", "Acquired"),
    ({"ownership_type": "pe_backed"}, "Fail", "Institutional"),
    ({"investors": ["fund-x"]}, "Fail", "Institutional"),
    ({"parent_company": "HoldCo"}, "Fail", "parent"),
    ({"last_deal_type": "series_b"}, "Fail", "Institutional"),
    ({"total_funding_usd_m": 5.0}, "Fail", "Institutional"),
    ({"last_deal_type": "grant", "total_funding_usd_m": 0.2, "ownership_verified": None}, "Flag", "Unclear funding"),
    ({"ownership_verified": None}, "Flag", "Ownership not verified"),
    ({"ownership_verified": None, "ownership_type": "private_unknown"}, "Flag", "private_unknown"),
    ({"ownership_verified": False}, "Fail", "no individual"),
    ({"sector": "restaurant"}, "Fail", "Business fit"),
    ({"flags": {"not_primary_business": True}}, "Fail", "primary"),
])
def test_screen_rules(kw, status, needle):
    r = screening.screen(co(**kw), TH, [ct()])
    assert r.status == status
    if needle:
        assert any(needle in x for x in r.reasons)


def test_private_unknown_is_never_founder_owned():
    r = screening.screen(co(ownership_type="private_unknown", ownership_verified=None), TH, [ct()])
    assert r.needs_ownership_webcheck and screening.blocks_introduction(r)


@pytest.mark.parametrize("title,expected", [("Founder & CEO", "TITLE_MATCH"), ("Dueño y Gerente General", "TITLE_MATCH"),
                                            ("VP Sales", "TITLE_MISMATCH"), ("Partner", "TITLE_AMBIGUOUS"),
                                            ("Presidente del Directorio", "TITLE_AMBIGUOUS"), ("", "TITLE_MISSING")])
def test_title_status(title, expected):
    assert screening.title_status(title) == expected


# ------------------------------------------------------------------ deliverability
@pytest.mark.parametrize("raw,bucket", [("Deliverable", "deliverable"), ("Success", "deliverable"),
                                        ("ServerIsCatchAll", "catchall"), ("MailboxValidationTimeout", "unconfirmed"),
                                        ("Risky", "unconfirmed"), ("MailboxDoesNotExist", "undeliverable"),
                                        ("", "missing"), ("weird", "unknown")])
def test_classify(raw, bucket):
    assert dv.classify_verification(raw) == bucket


def test_routing_sends_nothing_unverified_to_email():
    c = {"c1": co()}
    routed, reps = dv.route_contacts([ct(contact_id="a", email_verification="MailboxValidationTimeout"),
                                      ct(contact_id="b", email_verification="", linkedin_url=""),
                                      ct(contact_id="c", email_verification="Undeliverable", linkedin_url="",
                                         mailing_address="1 Example St")], c)
    assert [r.recommended_channel for r in routed] == ["linkedin-only", "none", "letter-only"]
    assert dv.gate(routed)["passed"] and dv.gate(routed)["email_eligible"] == 0


def test_gate_blocks_forced_email_and_bounce_rate():
    bad = [ct(contact_id=f"x{i}", email_verification="Deliverable", recommended_channel="email") for i in range(9)]
    bad.append(ct(contact_id="dead", email_verification="Undeliverable", recommended_channel="email"))
    g = dv.gate(bad)
    assert not g["passed"]
    rules = {v["rule"] for v in g["violations"]}
    assert {"undeliverable_in_email_set", "bounce_rate_over_threshold"} <= rules


def test_gate_no_email_contacts_are_not_failures_and_catchall_rules():
    g = dv.gate([ct(email=""), ct(contact_id="k2", email_verification="ServerIsCatchAll")])
    assert g["passed"] and g["email_eligible"] == 1
    assert any(v["rule"] == "high_catchall_share" for v in g["violations"])
    assert not dv.gate([ct(email_verification="ServerIsCatchAll")], strict=True)["passed"]


def test_geography_mismatch_and_company_page():
    rep = dv.check_contact(ct(location_country="CA", linkedin_url="https://linkedin.com/company/x"), co())
    assert rep["recommended_channel"] == "none" and not rep["usable"]
    assert any("company page" in w for w in rep["warnings"])


# ------------------------------------------------------------------ voice + copy
def test_voice_profile_refuses_raw_email(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "VOICE_DIR", tmp_path)
    with pytest.raises(voice.VoiceProfileError):
        voice.save("s1", "# Voice profile\nSubject: hi\nFrom: me\nbody")
    with pytest.raises(voice.VoiceProfileError):
        voice.save("s1", "# Voice profile\nwrite to me at a@b.com")
    r = voice.save("s1", "# Voice profile — s1\n- Typical length: 100-150 words")
    assert r["word_range"] == (85, 172)
    assert voice.load("unknown")[1] == "neutral-default"


BODY = " ".join(["word"] * 110)


def cp(**kw):
    base = dict(contact_id="k1", company_id="c1", email1_subject="your contracts", email1_body=BODY,
                linkedin_note="Dana, just emailed you; glad to connect.", sign_off="Thirty years of renewals is rare.")
    base.update(kw)
    return OutreachCopy(**base)


def test_copy_passes_clean():
    assert check(cp(), "email", "US")["passed"]


@pytest.mark.parametrize("kw,channel,country,needle", [
    ({"email1_body": "Hi {{FirstName}} " + BODY}, "email", "US", "placeholder"),
    ({"email1_body": "Hi $first_name " + BODY}, "email", "US", "placeholder"),
    ({"linkedin_note": "x" * 301}, "email", "US", "301 chars"),
    ({"email1_body": BODY + " Thirty years of renewals is rare."}, "email", "US", "sign-off"),
    ({"email1_body": " ".join(["w"] * 40)}, "email", "US", "outside"),
    ({"email1_body": BODY + " guaranteed"}, "email", "US", "prohibited"),
    ({}, "email", "ES", "opt-out"),
    ({}, "linkedin-only", "US", "no email"),
    ({"letter_hook": ""}, "letter-only", "US", "letter_hook"),
])
def test_copy_errors(kw, channel, country, needle):
    r = check(cp(**kw), channel, country)
    assert not r["passed"] and any(needle in e for e in r["errors"]), r["errors"]


def test_spanish_opt_out_variants_accepted():
    for line in ['basta con responder "no"', "si prefiere que no le escriba más", "darse de baja"]:
        assert check(cp(email1_body=BODY + " " + line), "email", "ES")["passed"]


def test_filler_is_a_warning_not_an_error():
    r = check(cp(email1_body="I hope this email finds you well. " + BODY + " leverage"), "email", "US")
    assert r["passed"] and len(r["warnings"]) >= 2


# ------------------------------------------------------------------ sequence + caps
def test_sequence_by_channel(svc):
    email = sequence.plan(ct(recommended_channel="email"), cp(letter_hook="hook"), "Proyecto X", "US", False)
    assert [s["day"] for s in email["steps"]] == [0, 1, 7, 14]
    assert all("just checking in" not in s["body"].lower() for s in email["steps"])
    li = sequence.plan(ct(recommended_channel="linkedin-only"), cp(linkedin_note="Hola Dana, me gustaría conectar."),
                       "Proyecto X", "US")
    assert [s["kind"] for s in li["steps"]] == ["linkedin_note"]
    with_letter = sequence.plan(ct(recommended_channel="email", mailing_address="1 Example St"),
                                cp(letter_hook="hook"), "Proyecto X", "US", letter_selected=True)
    assert with_letter["steps"][-1]["kind"] == "letter"
    none = sequence.plan(ct(recommended_channel="none"), cp(), "Proyecto X", "US")
    assert none["blocked"] and not none["steps"]


def test_letter_approval_refused_at_zero_postage_cap(svc):
    did = outreach.create_draft(svc.store, "letter", "s1", "c1", "hook")
    with pytest.raises(budgets.OverCap):
        svc.approve_draft(did, "Partner Name")


def test_weekly_cap_counts_companies_not_touches(svc, monkeypatch):
    monkeypatch.setattr(outreach, "MAX_OWNER_OUTREACH_PER_SEARCHER_PER_WEEK", 1)
    outreach.create_draft(svc.store, "owner_outreach", "s1", "c1", "hola")
    outreach.create_draft(svc.store, "linkedin_note", "s1", "c1", "hola")      # same company: fine
    with pytest.raises(outreach.OutreachPolicyError, match="cap"):
        outreach.create_draft(svc.store, "owner_outreach", "s1", "c2", "hola")


def test_budget_check():
    assert budgets.check("contact_lookups", 10)["ok"]
    with pytest.raises(budgets.OverCap):
        budgets.check("contact_lookups", 51)
    with pytest.raises(budgets.OverCap):
        budgets.check("letters_live_usd", 1.0)
