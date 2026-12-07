---
name: succed-scoring
description: How the Succed Searcher Score, Company Score and Fit Index work. Covers dimensions, weights, caps, knock-outs, confidence and gates. Use it when explaining a score, preparing evidence for a rating, or proposing weight changes.
---

# Succed scoring reference

The source of truth is `config/scoring/searcher_v1.yaml`, `company_v1.yaml` and `fit_v1.yaml`. Read the YAML; do not rely on memory for weights.

## Searcher Score (0–100)
- There are 7 dimensions, each rated 0–5 by the searcher-evaluator. A rating **without evidence is ignored** and scores 0, which also widens the confidence interval.
- Factual caps:
  - thesis universe < 300 → thesis_quality capped at 2.5; universe > 20,000 → capped at 3.0;
  - personal runway < 24 months → commitment_structure capped at 2.5;
  - not full-time → capped at 1.5.
- Bands: 80+ fast-track · 70–79 standard review · 60–69 coaching path · <60 decline with feedback.
- Protected attributes are rejected by the engine (config `protected_attributes`).

## Company Score (0–100)
- There are 8 dimensions scored 0–1 with piecewise-linear rules, then weighted.
- Missing inputs score 0 and reduce `data_completeness`. Confidence half-width = 3 + 20 × (1 − completeness).
- Knock-outs:
  - EBITDA < $1M → routed to the self-funded tier;
  - losses → cap 40;
  - top customer > 30% → cap 55;
  - distressed → cap 30;
  - heavily regulated → cap 60;
  - owner holds all relationships → cap 60;
  - start-up with no profit history → cap 30.

## Fit Index (0–100)
- Gate: Searcher ≥ 70 AND Company ≥ 70. If the company score has low confidence, its **lower bound** must clear 70.
- Components: thesis match 35, operator match 20, investor capacity 15, quality base 20, semantic similarity 10.
- Owner protection: at most 4 searchers per company, a 21-day exclusivity window, and weekly outreach caps.

## Changing weights
1. Copy the YAML to a new version file (for example `searcher_v2.yaml`) and bump `version`.
2. Run `pytest`. The engine validates that weights sum to 100.
3. Record the partner sign-off in `docs/governance.md` (change log).
