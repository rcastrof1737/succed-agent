---
description: "Assemble the Investment Committee memo (Layer 4)"
argument-hint: "<searcher_id> <company_id>"
---

Use the **diligence-agent** to run the QoE pre-check on the available data room, then call `draft_ic_memo` for $ARGUMENTS with the thesis summary, QoE findings, risks and an explicit assumptions `case`. Queue it with `create_draft(kind="ic_memo")`.
