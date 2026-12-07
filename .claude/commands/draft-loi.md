---
description: "Draft a non-binding LOI from the jurisdiction template (Layer 4)"
argument-hint: "<company_id> <buyer_entity> <ev_usd_m> [jurisdiction]"
---

Use the **diligence-agent** to justify the valuation, call `draft_loi` for $ARGUMENTS, and queue the result with `create_draft(kind="loi")`.
Flag every assumption and anything counsel must review.
