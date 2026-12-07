# Succed: AI deal-matching for search funds

Succed connects **searchers** (entrepreneurs through acquisition), **SMB owners** looking for a successor, and **investors** such as Altos Andes Capital. It runs as an agent platform inside **Claude Code**: eight specialist subagents cover the five AI layers plus searcher selection, outreach writing and syndicate building. A deterministic, tested Python engine (32 MCP tools, 88 tests) scores, gates and audits everything the agents propose.

> **Design principle:** the LLM reads and proposes; the engine scores; humans approve anything that leaves the platform.

## The AI layers

| Layer | Claude Code subagent | What it does | Engine (MCP `succed`) |
|---|---|---|---|
| 0. Searcher selection | `searcher-evaluator` | Reads CV, thesis, references and case notes, then rates 7 dimensions with cited evidence | Searcher Score 0–100, bands, factual caps, protected-attribute guard |
| 1. Origination | `origination-agent` | Builds owner-transition target lists, verifies ownership, finds owner contacts | Import/dedupe by domain, Pass/Fail/Flag screen, contact checks, **deliverability gate** |
| 1b. Outreach | `outreach-writer` | Learns the searcher's own voice; writes Email 1, LinkedIn note, sign-off, letter paragraph | Voice profile store, copy checks, email-first sequence queued for approval |
| 2. Screening | `screening-agent` | Extracts a CompanyProfile from CIMs with exact-quote evidence; rebuilds economic EBITDA | Company Score ± confidence, knock-outs, economic EBITDA bridge, benchmark multiples |
| 3. Matching | `matching-agent` | Judges semantic fit and explains each introduction | Fit Index, ≥70/≥70 gate, screen-aware holds, max 4 searchers per company |
| 4. Diligence and execution | `diligence-agent` | Checklist, red flags, valuation, financing, LOI and IC memo | Deal returns (attribution, scenarios, bid ceiling, covenants), lender debt capacity, SBA checks (US only) |
| 4b. Syndicate | `syndicate-agent` | Shortlists co-investors to fill the equity gap | Investor scoring and pipeline stages |
| 5. Learning loop | `learning-agent` | Weekly investor scorecard, monthly board alerts, quarterly recalibration | Scorecard, in-search alerts, logistic calibration with fairness guard |

`run_cycle` / `/run-cycle` chains layers 1–3 and the outreach layer with approval gates. Spend gates (G1 data, G2 contacts) need a human, or `--auto` within the budget caps. The cycle **always halts before anything is sent**.

See [`docs/architecture.md`](docs/architecture.md) for the full design and [`docs/proof-run/`](docs/proof-run/README.md) for a full run on hypothetical data.

## What's new in v0.2

- **Outreach discipline**, adapted from the search-fund outreach skills in [opensourcing-release](https://github.com/nicogoldberg1-rgb/opensourcing-release):
  - ownership must be verified, and `private_unknown` is never treated as founder-owned;
  - owner contacts are checked for title, geography and LinkedIn type;
  - a hard deliverability gate means no email goes to unverified, timeout or bouncing addresses;
  - copy is written in the searcher's own voice and passes structural checks;
  - outreach follows an email-first sequence;
  - spend caps are hard, and postage ships at 0;
  - a gated run-cycle produces a funnel summary.
- **Deal finance** from Anthropic's financial-services plugins, Oria's finance skills, LIVMO's debt-capacity method and the ExitValue.ai multiples index:
  - an economic EBITDA bridge;
  - deal returns with attribution, bear/base/bull, an entry × exit grid, a bid ceiling and covenant headroom;
  - lender debt capacity, with SBA 7(a) checks for US deals only;
  - benchmark multiples that never impute;
  - a diligence checklist with citation-checked red flags.
- **Syndicate building** adapted from [claude-investor-shortlist](https://github.com/Hectelion-SA/claude-investor-shortlist).
- Every source is credited in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Quick start

```bash
git clone <this repo> && cd succed-agent
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"          # add ,agent for the Agent SDK runner
pytest                            # 88 tests
python scripts/run_hypothetical.py   # full gated cycle + finance on HYPOTHETICAL data -> docs/proof-run/
python -m succed.cli demo         # loads SYNTHETIC data (fictitious companies/searchers)
python -m succed.cli match s-001
```

### In Claude Code

```bash
cd succed-agent
claude                            # approve the project MCP server "succed" when prompted
```

Then try:

```
/demo
/screen-company data/sample/teaser_proyecto_faro.md
/match s-001
/draft-outreach s-001 c-001 es
/pilot-scorecard altos-andes 2026-11-26
/returns
/run-cycle s-101 data/hypothetical/companies.csv data/hypothetical/contacts.json data/hypothetical/copy.json
/economic-ebitda   /deal-returns   /debt-capacity   /dd-checklist   /investor-shortlist
```

Outbound drafts wait for a **human** approval, which agents cannot give:

```bash
python -m succed.cli drafts --status pending_approval
python -m succed.cli approve 1 --by "Rodrigo Castro" --note "OK to send from my mailbox"
```

### Headless (scheduled jobs, CI, back-office)

```bash
pip install -e ".[agent]"
python -m succed.agent_runner "/pilot-scorecard altos-andes"
```

The runner uses the same subagents, commands and MCP server. It cannot use Bash, cannot edit files and cannot approve drafts.

### Other MCP clients (Claude Desktop, etc.)

Point the client at `python -m succed.mcp_server` (stdio) and set `SUCCED_DB` to the database path.

## Repository map

```
CLAUDE.md                  operating rules Claude follows in this repo
.claude/agents/            8 subagents (layers 0–5, outreach writer, syndicate)
.claude/commands/          23 slash commands
.claude/skills/            scoring reference skill
.claude/settings.json      permissions: approvals and network calls denied to agents
.mcp.json                  registers the succed MCP server
succed/                    engine: scoring/, returns, thesis, store, outreach, pipeline, documents, calibration, mcp_server, cli
config/scoring/*.yaml      versioned weights (partners tune them; no code change)
config/investors/          investor profiles (Altos Andes: published criteria + flagged hypotheses)
templates/                 LOIs by jurisdiction, IC memo, owner outreach (ES/EN)
data/sample/               SYNTHETIC demo data only
data/hypothetical/         HYPOTHETICAL proof scenario (17 companies, each exercising a rule)
data/benchmarks/           SMB deal multiples (ExitValue.ai index, CC BY 4.0)
config/budgets.yaml        hard spend caps (postage ships at 0)
docs/                      architecture, scoring methodology, governance, pilot playbook, roadmap
tests/                     pytest suite (scoring, gates, policies, returns, calibration, MCP)
```

## Important

- **Demo data is fictitious.** Load real deals into a private database (`SUCCED_DB`), never into `data/sample/`.
- **Not legal or investment advice.** LOIs and memos are drafts for counsel and the investment committee.
- The illustrative IRR/MOIC model (`/returns`) represents a **median** search under stated assumptions. It is not a forecast and not a benchmark.
- Scoring weights are v1 **hypotheses** based on public criteria and the Stanford GSB / IESE search fund studies. Calibrate them on outcomes before relying on them.
