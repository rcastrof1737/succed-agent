---
description: "Generate sharper niche theses when the universe is too small or too broad"
argument-hint: "<searcher_id or thesis>"
---

Use the **searcher-evaluator** to propose niches for $ARGUMENTS in four ways (adapted from industry-ideation, opensourcing-release, MIT):
1. **Adjacent:** industries next to the current thesis.
2. **Drill-down:** sub-niches of a broad sector.
3. **Macro thesis:** a trend → sub-themes → specific niches.
4. **Bottom-up:** start from the searcher's operating edge.

For each candidate, write a structured `Thesis` and call `size_thesis`. Keep only universes between 300 and 20,000, and give the buy-box for each.
