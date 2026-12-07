---
description: "Draft owner outreach for one contact (alias of /write-outreach)"
argument-hint: "<searcher_id> <company_id> [language]"
---

Use the **outreach-writer** agent for $ARGUMENTS. The contact must already be routed by `check_contacts`.

Then `validate_copy` and `queue_sequence`. Show the draft ids; a human approves them with `succed approve <id> --by <name>`.
