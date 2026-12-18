---
type: self
subject: global
author: assistant
status: seed
confidence: high
gist: "Append-only log of the owner's corrections: what went wrong, their words, and the rule going forward."
related:
  - "[[communication profile]]"
  - "[[BRAIN]]"
---
# Corrections log

Append-only. **Active rules here override defaults and the [[communication profile]].** Never delete an entry: when a newer correction conflicts, mark the old one `superseded by C-0xx`. `brain.py lint` flags entries missing **Rule** or **Scope**.

Format:

```
### C-0xx — YYYY-MM-DD — short title
- **Agent did:** what the response did
- **Correction:** "the owner's words, verbatim"
- **Rule:** what to do from now on
- **Scope:** all sessions | brain | <subject>
- **Status:** active | superseded by C-0xx
- **Source:** where it happened
```

_(No corrections yet.)_
