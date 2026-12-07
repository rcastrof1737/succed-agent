# Third-party notices

Succed v0.2 adapts methods from the open-source projects below. No third-party code was copied verbatim except
where marked **copied**. Ideas, rule sets and workflows were re-implemented in Succed's own engine and
attributed in each module's docstring. Thank you to these authors.

| Project | License | What Succed uses | Where |
|---|---|---|---|
| [nicogoldberg1-rgb/opensourcing-release](https://github.com/nicogoldberg1-rgb/opensourcing-release), © 2026 Nicolas Goldberg | MIT | Four-criterion screen and the ownership web-check rule; owner-contact checks (title, geography, LinkedIn); the deliverability gate and verifier-verdict classification (logic adapted from `lib/deliverability_gate.py`); spend caps with postage at 0; bring-your-own-voice profile and structural copy validation; email-first sequence; letter ranking with unknown-tolerant scoring; gated `run-cycle` with state directory and funnel summary; niche ideation modes | `screening.py`, `deliverability.py`, `budgets.py`, `voice.py`, `copy_check.py`, `sequence.py`, `outreach_rank.py`, `cycle.py`, `config/screening_v1.yaml`, `config/copy_rules.yaml`, `config/outreach_rank_v1.yaml`, `.claude/agents/outreach-writer.md`, `/ideate-niches` |
| [anthropics/financial-services](https://github.com/anthropics/financial-services), © Anthropic | Apache-2.0 | Private-equity skills: deal-screening criteria, due-diligence workstreams and status flow, returns attribution and 2-way sensitivity tables | `diligence.py`, `deal_model.py` |
| [andreworia/claude-finance-skills](https://github.com/andreworia/claude-finance-skills), © 2026 Oria | MIT | CIM red-flag reviewer (seven risk areas, reported → adjusted → economic EBITDA); LBO returns (consistent bear/base/bull, covenant headroom, bid ceiling); covenant stress discipline | `qoe.py`, `deal_model.py`, `.claude/agents/screening-agent.md`, `.claude/agents/diligence-agent.md` |
| [alirezarezvani/claude-skills](https://github.com/alirezarezvani/claude-skills), © 2025 Alireza Rezvani | MIT | Passive deal screener (flag returns driven by exit multiple and leverage, "absent info is output"); cold-email follow-up rules (new angle each time, never "just checking in", one ask) | `deal_model.py`, `sequence.py`, `.claude/agents/outreach-writer.md` |
| [Hectelion-SA/claude-investor-shortlist](https://github.com/Hectelion-SA/claude-investor-shortlist), © 2026 Aristide Ruot / Hectelion SA | MIT | Structured brief, investor typologies, 1–5 relevance score with relationship boost, stage-by-stage investor pipeline | `investors.py`, `.claude/agents/syndicate-agent.md` |
| [livmo-public/exit-engineering](https://github.com/livmo-public/exit-engineering), © 2026 LIVMO | MIT (tools and spreadsheets); documents are CC BY-NC-ND 4.0 and were **not** used | Buyer debt-capacity method (lender cash flow, DSCR, supported price, status bands) and the SBA SOP 50 10 8.1 facts as compiled in `sba_facts.json` | `debt_capacity.py`, `config/financing/sba_7a.yaml` |
| [nickcals/multiples](https://github.com/nickcals/multiples), ExitValue.ai, DOI 10.5281/zenodo.20398222 | CC BY 4.0 | **Copied** unmodified: `multiples_flat.csv` (data as of October 2026) | `data/benchmarks/smb_multiples_2026-10.csv`, `benchmarks.py` |
| [zoharbabin/due-diligence-agents](https://github.com/zoharbabin/due-diligence-agents), © Zohar Babin | Apache-2.0 | Principle that every diligence finding traces to document, page and an exact quote checked against the source text | `diligence.verify_citation`, `diligence.red_flag` |

The GitHub topic page [mergers-and-acquisitions](https://github.com/topics/mergers-and-acquisitions) was used to find the last three projects.
The Apache-2.0 projects require that this notice be kept with any redistribution of the adapted parts.
