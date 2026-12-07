---
description: "One gated outreach cycle for a searcher: screen, match, contacts, copy, sequences (never sends)"
argument-hint: "<searcher_id> [companies.csv] [contacts.json] [copy.json] [--auto]"
---

Run `python -m succed.cli cycle` for $ARGUMENTS, or the `run_cycle` MCP tool.
- Spend gates G1 (company rows) and G2 (contacts and verifications) need the user's approval, or `--auto`, which stays inside the caps in `config/budgets.yaml`.
- The cycle always halts at G4 with drafts pending human approval.

Show the funnel from `runs/cycle-*/summary.md`: what came in, what was screened out and why, the channel routing, the deliverability gate, copy failures and drafts queued. Then list the next human actions.
