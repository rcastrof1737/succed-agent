---
description: "Rank introduced companies before paying for letters"
argument-hint: "<company ids>"
---

Call `rank_outreach` for $ARGUMENTS.
- Show the ranked table with the coverage line, and say which part of the table is fuzzy when coverage is thin.
- Offer the suggested cutoffs as options. The human picks N; never pick it silently.
- Postage is refused while `letters_live_usd` is 0 in `config/budgets.yaml`.
