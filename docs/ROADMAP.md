# Future scope

Ideas not built yet, roughly in order of value. Nothing here is promised.

| # | Idea | What it would do | Why | Effort |
|---|---|---|---|---|
| 1 | **Spark ideas** | "Leon, spark ideas for project X": the agent walks pattern siblings in other subjects and saves each proposal as an idea page | The main value: new ideas from other fields. `idea mark` already records outcomes | S |
| 2 | **Review loop** | A few questions a week from your highlights, key terms and stale pages; answers go to the learning trail | Turns stored knowledge into retained knowledge | S |
| 3 | **Zotero import** | Read-only `brain.py zotero` from a copy of Zotero's local database: collections → subjects, annotations → highlight rules; re-runs add only what's new | Most researchers keep papers there | M |
| 4 | **Benchmark** | A fictional vault plus fixed questions, answered with and without Leon | Turns "possible token savings" and interpolation quality into numbers | M |
| 5 | **Release polish** | Tests on every push (CI), a v0.1 tag, repo description and topics, a graph screenshot | Trust and discoverability | S |
| 6 | **Leak guard** | A pre-commit hook that checks commits against a private denylist kept outside the repo | Stops private notes reaching a public fork | S |
| 7 | **Scale test** | 5,000 synthetic pages; index the pairwise scoring if it gets slow | Fine at hundreds of pages today | M |
| 8 | **Scheduled sleep + weekly digest** | Reindex on a schedule and send a short summary of new bridges and stale pages | Upkeep without asking | S |
| 9 | **Spaced-repetition export** | Export key terms and claims as flashcards (e.g. Anki) | Pairs with the review loop | S |
| 10 | **MCP server** | Expose ingest, query and candidates to any MCP-capable agent | Use Leon from more tools | M |
| 11 | **Local embeddings (opt-in, never default)** | Meaning-based matching without the agent, for very large vaults | Needs a model download and a running service; [semantic re-rank](DESIGN.md#semantic-re-rank) covers most vaults | M |

S = a session or two, M = a few sessions. Have an idea? Open an issue.
