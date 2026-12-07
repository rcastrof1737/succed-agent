---
description: "Draft owner outreach for human approval"
argument-hint: "<searcher_id> <company_id> [language]"
---

Use the **origination-agent** to draft one personalised owner message for $ARGUMENTS from the templates, then queue it with `create_draft(kind="owner_outreach")`.
Show the draft and its id. A human approves it with: `succed approve <id> --by <name>`.
