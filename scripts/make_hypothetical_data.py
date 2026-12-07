"""Write the HYPOTHETICAL proof dataset (fictitious companies, people and emails; .example domains).

Every company is built to exercise one rule, so the proof run can show each rule firing.
"""
import csv
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "hypothetical"
OUT.mkdir(parents=True, exist_ok=True)

GOOD = dict(revenue_usd_m=16.0, ebitda_usd_m=2.8, ev_usd_m=16.8, ebitda_margin_pct=17.5, fcf_conversion_pct=78,
            recurring_revenue_pct=72, top_customer_pct=9, capex_pct_revenue=2.5, revenue_growth_pct=7,
            years_of_financials=5, second_tier_management="true", owner_transition_months=12, owner_age=63,
            defensibility_rating=4, improvement_levers="sales|pricing", founded_year=1994, employees=85,
            ownership_type="founder-owned", ownership_verified="true", sector="b2b_services",
            business_model="b2b_services", country="US")

def co(cid, alias, domain, purpose, **over):
    r = dict(GOOD)
    r.update(company_id=cid, alias=alias, domain=domain, source="off_market_agent",
             description=f"{purpose} (HYPOTHETICAL company for the proof run)")
    r.update(over)
    return r

companies = [
    co("h-01", "Proyecto Faro Norte", "faronorte.example", "Facility maintenance under multi-year contracts; clean pass"),
    co("h-02", "Proyecto Brisa", "brisa-labs.example", "Water testing laboratory; Spain; catch-all mailbox",
       country="ES", sector="testing_inspection", business_model="testing_inspection", founded_year=1989),
    co("h-03", "Proyecto Cordillera", "cordillera-servicios.example", "Industrial cleaning contracts; Chile; email unconfirmed",
       country="CL", ebitda_usd_m=2.1, ev_usd_m=12.6, revenue_usd_m=13.0, employees=140),
    co("h-04", "Proyecto Roble", "roble-maint.example", "HVAC service contracts; owner email bounces; letter only"),
    co("h-05", "Proyecto Espejo", "espejo-group.example", "Looks founder-owned, actually a PE roll-up platform",
       ownership_verified="false", investors="hypothetical-capital-partners", parent_company="Hypothetical Holdings LP"),
    co("h-06", "Proyecto Ocaso", "ocaso.example", "Sold to a strategic buyer last year", last_deal_type="acquisition"),
    co("h-07", "Proyecto Niebla", "niebla.example", "Ownership unknown in the data source",
       ownership_type="private_unknown", ownership_verified=""),
    co("h-08", "Proyecto Cohete", "cohete.example", "Venture-backed services platform",
       last_deal_type="series_a", total_funding_usd_m=12.0, ownership_type="vc_backed", ownership_verified=""),
    co("h-09", "Proyecto Sabor", "sabor.example", "Quick-service restaurant chain (outside thesis)",
       sector="restaurant_qsr", business_model="restaurant", country="US"),
    co("h-10", "Proyecto Semilla", "semilla.example", "Too small: EBITDA below US$1M",
       revenue_usd_m=4.0, ebitda_usd_m=0.7, ev_usd_m=3.5, employees=25),
    co("h-11", "Proyecto Ancla", "ancla.example", "One customer is 40% of revenue", top_customer_pct=40),
    co("h-12", "Proyecto Puente", "puente-services.example", "Clean company; contact found is a same-name person abroad"),
    co("h-13", "Proyecto Vela", "vela-inspect.example", "Inspection services; only a VP contact found",
       sector="testing_inspection", business_model="testing_inspection"),
    co("h-14", "Proyecto Prisma", "prisma-facilities.example", "Clean company; draft copy is broken"),
    co("h-15", "Proyecto Faro Norte (broker listing)", "https://www.faronorte.example/", "Same company as h-01 from a broker feed"),
    co("h-16", "Proyecto Grano", "grano.example", "Received a government grant; unclear funding",
       last_deal_type="grant", total_funding_usd_m=0.4, ownership_verified=""),
    co("h-17", "Proyecto Pacífico", "pacifico-servicios.example", "B2B services in Ecuador (outside thesis geographies)",
       country="EC"),
]
fields = list(companies[0].keys())
for c in companies:
    for f in c:
        if f not in fields:
            fields.append(f)
with open(OUT / "companies.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(companies)

def ct(cid, company, first, last, title, email, verdict, li="", country="", addr="", **kw):
    return dict(contact_id=cid, company_id=company, first_name=first, last_name=last, title=title, email=email,
                email_verification=verdict, linkedin_url=li, location_country=country or "", mailing_address=addr,
                source="web", **kw)

contacts = [
    ct("k-01", "h-01", "Dana", "Whitlock", "Founder & CEO", "dana@faronorte.example", "Deliverable",
       "https://www.linkedin.com/in/example-dwhitlock", "US", "100 Example Rd, Springfield, ST 00000"),
    ct("k-02", "h-02", "Lucía", "Martín", "Fundadora y Directora General", "lucia@brisa-labs.example", "ServerIsCatchAll",
       "https://www.linkedin.com/in/example-lmartin", "ES"),
    ct("k-03", "h-03", "Jorge", "Pérez", "Gerente General y Dueño", "jperez@cordillera-servicios.example",
       "MailboxValidationTimeout", "https://www.linkedin.com/in/example-jperez", "CL"),
    ct("k-04", "h-04", "Ray", "Okafor", "Owner", "ray@roble-maint.example", "MailboxDoesNotExist", "", "US",
       "200 Example Ave, Riverton, ST 00000"),
    ct("k-05", "h-05", "Sam", "Lee", "CEO", "sam@espejo-group.example", "Deliverable", "", "US"),
    ct("k-12", "h-12", "Alex", "Grant", "President", "alex.grant@other-firm.example", "Deliverable",
       "https://www.linkedin.com/company/example-other-firm", "CA"),
    ct("k-13", "h-13", "Morgan", "Hale", "VP Operations", "mhale@vela-inspect.example", "Deliverable",
       "https://www.linkedin.com/in/example-mhale", "US"),
    ct("k-14", "h-14", "Chris", "Nolan", "Owner & President", "chris@prisma-facilities.example", "Deliverable",
       "https://www.linkedin.com/in/example-cnolan", "US"),
]
(OUT / "contacts.json").write_text(json.dumps(contacts, indent=2, ensure_ascii=False), encoding="utf-8")

EN_BODY = ("Hi {first},\n\nI came across {co} while looking at maintenance businesses that run on long contracts, and "
           "{fact} stood out to me. I'm {searcher}, and with a small group of investors who back first-time CEOs I'm looking "
           "for one company to run for the long term, keeping the team and the name.\n\n"
           "I don't know if you've thought about what the next stage looks like for you. If you have, I'd value a "
           "20-minute call to hear how you built it. If the timing is wrong, a one-line reply is plenty.\n\n"
           "Best,\n{searcher}")
copies = [
    dict(contact_id="k-01", company_id="h-01", language="en", email1_subject="your service contracts",
         email1_body=EN_BODY.format(first="Dana", co="Proyecto Faro Norte", searcher="Demo Searcher",
                                    fact="three decades of contract renewals with the same clients"),
         linkedin_note="Dana, I just emailed you about Proyecto Faro Norte. Thirty years of renewals is rare; would be glad to connect.",
         sign_off="Keeping the same clients for three decades says a lot about how your team works.",
         letter_hook="Dana, thirty years of renewals with the same clients is the kind of business I would like to look after.",
         voice_profile="s-101"),
    dict(contact_id="k-02", company_id="h-02", language="es", email1_subject="su laboratorio en Valencia",
         email1_body=("Hola Lucía,\n\nConocí Proyecto Brisa buscando laboratorios con contratos marco de varios años, y me "
                      "llamó la atención que la acreditación esté a nombre de la empresa y no de una persona. Soy Demo Searcher; "
                      "junto a un grupo de inversionistas que apoya a nuevos directores generales, busco una sola empresa para "
                      "dirigir a largo plazo, manteniendo el equipo y el nombre.\n\nNo sé si ha pensado en cómo quiere que sea la "
                      "próxima etapa. Si es así, me encantaría una llamada de 20 minutos para entender cómo la construyó. Si "
                      "prefiere que no le escriba más, basta con responder \"no\".\n\nSaludos,\nDemo Searcher"),
         linkedin_note="Lucía, le acabo de escribir por correo sobre Proyecto Brisa. Me encantaría conectar.",
         sign_off="Que la acreditación sea de la empresa dice mucho de cómo la ha construido.", voice_profile="s-101"),
    dict(contact_id="k-03", company_id="h-03", language="es",
         linkedin_note="Jorge, vi que Proyecto Cordillera lleva años atendiendo a la industria en Antofagasta. Busco una empresa para dirigir a largo plazo y me gustaría conversar.",
         voice_profile="s-101"),
    dict(contact_id="k-04", company_id="h-04", language="en",
         letter_hook="Ray, I'm writing because Proyecto Roble has kept the same commercial HVAC clients for years, and I'm looking for one business to run for the long term.",
         voice_profile="s-101"),
    dict(contact_id="k-13", company_id="h-13", language="en", email1_subject="inspection work",
         email1_body=EN_BODY.format(first="Morgan", co="Proyecto Vela", searcher="Demo Searcher",
                                    fact="the share of repeat inspection contracts"),
         linkedin_note="Morgan, I just emailed you about Proyecto Vela; glad to connect.",
         sign_off="Repeat inspection work is earned one visit at a time.", voice_profile="s-101"),
    dict(contact_id="k-14", company_id="h-14", language="en", email1_subject="quick question",
         email1_body="Hi {{FirstName}},\n\nI hope this email finds you well. We leverage innovative, seamless and robust "
                     "solutions. Guaranteed best price, all cash.\n\nBest",
         linkedin_note="x" * 320, sign_off="Great company.", voice_profile="s-101"),
]
(OUT / "copy.json").write_text(json.dumps(copies, indent=2, ensure_ascii=False), encoding="utf-8")

searcher = {
    "investor_id": "altos-andes", "funded_on": "2026-06-01",
    "assessment": {
        "searcher_id": "s-101", "name": "Demo Searcher (hypothetical)",
        "ratings": {
            "operator_capability": {"rating": 4, "evidence": [{"text": "Ran a 90-person services P&L for four years", "source": "cv"}]},
            "search_readiness": {"rating": 4, "evidence": [{"text": "ETA course; weekly plan of 40 owner calls", "source": "thesis"}]},
            "thesis_quality": {"rating": 4, "evidence": [{"text": "Contracted B2B services and testing labs, US/Spain/Chile", "source": "thesis"}]},
            "thesis_founder_fit": {"rating": 4, "evidence": [{"text": "Eight years selling maintenance contracts", "source": "cv"}]},
            "coachability_judgment": {"rating": 3.5, "evidence": [{"text": "Revised valuation view after case feedback", "source": "case"}]},
            "network_origination": {"rating": 3.5, "evidence": [{"text": "Two broker relationships in target states", "source": "reference:broker"}]},
            "commitment_structure": {"rating": 4, "evidence": [{"text": "Full-time, 30 months of runway", "source": "interview"}]}},
        "facts": {"etas_training": True, "full_time": True, "personal_runway_months": 30, "addressable_universe": 1800,
                  "strengths": ["sales", "ops", "pricing"], "geographies": ["US", "ES", "CL"]},
        "syndicate_capacity_usd_m": 10.0},
    "thesis": {"thesis_id": "t-101", "searcher_id": "s-101", "sectors": ["b2b_services", "testing_inspection"],
               "geographies": ["US", "ES", "CL"], "ev_usd_m": [10, 30], "ebitda_usd_m": [1.5, 5.0],
               "business_models": ["b2b_services", "testing_inspection"], "keywords": ["contracts", "maintenance", "testing"],
               "text": "Contracted B2B services and testing laboratories in the US, Spain and Chile."},
}
(OUT / "searcher.json").write_text(json.dumps(searcher, indent=2, ensure_ascii=False), encoding="utf-8")

(OUT / "voice_profile_s-101.md").write_text("""# Voice profile — s-101
_Derived from 5 HYPOTHETICAL samples on 2026-12-07._

## Structure
- Opener: one specific fact about the company's history or customers
- Body: one sentence on who I am and that investors back me; continuity for team and name
- Ask: a 20-minute call, with an easy way out ("a one-line reply is plenty")
- Sign-off: "Best," / "Saludos," + first name

## Length & format
- Typical length: 100-150 words, 3 short paragraphs, "Hi <First>," greeting, no bullets

## Tone
- Register: warm, direct
- Person: I
- Signature moves: names the specific fact early; offers an exit line

## Identity (for the Email 1 bio)
- "with a small group of investors who back first-time CEOs" (searcher's own words)

## Do-not list (learned)
- No price talk, no "all cash", no flattery without a fact
""", encoding="utf-8")

investors = [
    ["investor_id", "name", "typology", "countries", "sectors", "ticket_min_usd_m", "ticket_max_usd_m", "search_fund_experience", "relationship", "stage"],
    ["i-01", "Hypothetical Search Partners", "search_fund_investor", "US|ES|CL", "", "0.25", "1.5", "true", "true", "identified"],
    ["i-02", "Andes Family Office (fictitious)", "family_office", "CL|US", "b2b_services", "0.5", "2.0", "true", "false", "identified"],
    ["i-03", "Iberia Angels (fictitious)", "hnwi", "ES", "", "0.1", "0.4", "false", "false", "identified"],
    ["i-04", "Growth Fund X (fictitious)", "pe_fund", "US", "software", "10", "40", "false", "false", "identified"],
    ["i-05", "Midwest Operators (fictitious)", "search_fund_investor", "US", "b2b_services|testing_inspection", "0.3", "1.0", "true", "false", "identified"],
    ["i-06", "Unknown Ticket FO (fictitious)", "family_office", "US", "", "", "", "false", "false", "identified"],
]
with open(OUT / "investors.csv", "w", newline="", encoding="utf-8") as f:
    csv.writer(f).writerows(investors)

deal = {"entry_ebitda_usd_m": 2.8, "entry_multiple": 6.0, "ebitda_growth": 0.07, "hold_years": 5, "senior_debt_x": 2.5,
        "seller_note_x": 0.5, "senior_rate": 0.105, "seller_rate": 0.06, "fcf_conversion": 0.65, "fees_pct_ev": 0.03,
        "covenant_max_leverage": 3.5, "target_irr": 0.25}
(OUT / "deal_h-01.json").write_text(json.dumps(deal, indent=2), encoding="utf-8")
add_backs = [
    {"label": "Owner salary above market", "amount_usd_m": 0.35, "category": "owner_comp", "evidence": "P&L 2025 p.4"},
    {"label": "Owner's personal vehicle", "amount_usd_m": 0.04, "category": "personal_expense", "evidence": "GL detail p.11"},
    {"label": "One-time legal settlement", "amount_usd_m": 0.12, "category": "one_off", "evidence": "Note 9, p.14"},
    {"label": "'Non-recurring' recruiting costs", "amount_usd_m": 0.09, "category": "recurring_one_off", "evidence": "CIM p.22"},
    {"label": "Run-rate pricing uplift", "amount_usd_m": 0.20, "category": "run_rate_synergy", "evidence": "CIM p.23"},
    {"label": "Consulting fees (no invoice)", "amount_usd_m": 0.06, "category": "other"},
]
(OUT / "addbacks_h-01.json").write_text(json.dumps({"reported_ebitda": 2.6, "operator_salary_usd_m": 0.25,
                                                    "add_backs": add_backs}, indent=2), encoding="utf-8")
print("written to", OUT)
