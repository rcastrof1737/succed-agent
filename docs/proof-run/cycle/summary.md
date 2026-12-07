# Outreach cycle s-101-2026-12-07

Mode: auto · Halted at: G4
Reason: G4: drafts are pending human approval (`succed drafts`, `succed approve <id> --by <name>`). Nothing has been sent.

## Funnel

- P1_ingest: rows_in_file=17, rows=16, duplicates_in_file_by_domain=['h-15'], already_known_by_domain={}
- P2_screen: Pass=10, Fail=4, Flag=2
- P3_match: introduce=7, hold=3, gated_out=6
- P4_contacts: contacts=7, channels={'email': 4, 'linkedin-only': 1, 'letter-only': 1, 'none': 1}, deliverability_gate_passed=True, projected_bounce_rate=0.0
- P7_sequences: drafts_queued=15, blocked={'no usable channel (wrong person, unverified email, no personal LinkedIn or address)': 1, 'copy failed checks': 1}, voice_profile=s-101

## Spend this cycle

- company_rows: 16 (cap 200)
- contact_lookups: 7 (cap 50)
- email_verifications: 7 (cap 50)
- letters_live_usd: 0 (cap 0)

Files: state.json, phase-2-screen.json, phase-3-match.json, phase-4-contacts.json, phase-6-rank.json, phase-7-sequences.json, auto-approvals.log, auto-halts.log
