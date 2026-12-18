# Leon: design

The paper behind Leon. For installation see the [README](../README.md); for the manual walkthrough see [ONBOARDING.md](ONBOARDING.md).

## Abstract

Researchers often run several projects, in the same domain or in different ones. Insight rarely moves between them: notes are siloed per project, and AI assistants forget everything between sessions. **Leon** is a personal knowledge base, kept as plain markdown and maintained by an LLM agent. It stores each idea once, links it to every project that uses it, and surfaces connections across domains. Its value is **interpolation**: research done in one context can generate ideas in another. The name comes from Leonardo da Vinci, whose notebooks mixed anatomy, hydraulics and art on the same page and reasoned by analogy across them, and from the Renaissance commonplace books that indexed excerpts by topic so ideas could be recombined. Leon is a digital version of that practice, with an agent doing the indexing and linking.

## 1. Why

```mermaid
flowchart TB
  subgraph Today["Typical setup: siloed notes"]
    direction LR
    A1[Project A notes] ~~~ B1[Project B notes] ~~~ C1[Project C notes]
  end
  subgraph Leon["Leon: linked through shared ideas"]
    direction LR
    A2[Project A] --> X((shared concept))
    B2[Project B] --> X
    C2[Project C] --> Y((shared method))
    A2 --> Y
  end
```

- **Silos**: what you learn for project A is invisible from project B.
- **Amnesia**: assistants re-derive context and repeat mistakes every session.
- **Search ≠ structure**: retrieval finds documents, not the relationships between them.

## 2. Architecture

```mermaid
flowchart TB
  U([Researcher]) <--> AG[LLM agent]
  AG -- reads first --> S[BRAIN.md<br/>schema + workflows]
  AG -- reads first --> SELF[self/<br/>profile · corrections · learning trail]
  AG <--> G
  subgraph G["Knowledge graph (markdown + wikilinks)"]
    direction LR
    IDX[index · log · bridges]
    subgraph SUB["per subject"]
      SRC[sources] --> CON[concepts]
      EPI[episodes] --> CON
      CON --> SYN[syntheses]
      ENT[entities] --> SYN
      PRJ[projects] -- borrows-from --> CON
    end
    PAT[patterns<br/>domain-free]
    CON -- instance-of --> PAT
  end
  T[brain.py] -- backlinks · index · lint · suggest · metrics --> G
```

| Page | Memory analogue | Holds |
|---|---|---|
| source | sensory input | raw papers and data (immutable) |
| episode | episodic | dated events: meetings, reading sessions |
| concept / entity | semantic | one idea, person, tool or dataset per page |
| synthesis | association | reviews, comparisons, conclusions |
| project | goals | a project and what it borrows |
| pattern | schema | a domain-free abstraction shared by concepts in 2+ subjects |

Typed relations in frontmatter: `supports` · `contradicts` · `part-of` · `used-in` · `prerequisite-for` · `borrows-from` · `instance-of` · `analogous-to`. Every page records its `author` (human or agent) and a `status` (seed → growing → evergreen).

## 3. How it works

```mermaid
flowchart LR
  IN[New material] -->|Ingest · encode| G[(Graph)]
  Q[Question] -->|Query · spreading activation| G
  G -->|answer + citations| R[Researcher]
  R -->|correction| C[Capture] --> SELF[(self/)]
  G -->|Reindex · sleep| G
  G -->|Lint · prune| G
```

| Operation | What happens |
|---|---|
| **Ingest** | Run `candidates` first (same / narrower / analogous / new); file the item; climb the ladder instance → concept → pattern; link across subjects; flag contradictions |
| **Query** | Index → two link hops out across subjects → cited answer, optionally saved as a synthesis |
| **Reindex** | Merge duplicates, promote mature pages, rebuild backlinks and the index, refresh bridge candidates |
| **Lint** | Report broken or ambiguous links, orphans, near-duplicates, thin patterns, stale and seed pages |
| **Capture** | Log each correction verbatim as a rule; every session reads the log first |

## 4. Interpolation and idea generation

```mermaid
flowchart LR
  subgraph cook["cooking"]
    P1[Sourdough project]
    CA((Caramelization))
  end
  subgraph chem["chemistry"]
    MR((Maillard reaction))
    FE((Fermentation))
  end
  subgraph garden["gardening"]
    P2[Compost project]
    CP((Composting))
  end
  PT{{"pattern: slow transformation by microbes"}}
  P1 -- borrows-from --> MR
  P1 -- borrows-from --> FE
  P2 -- borrows-from --> CP
  FE -- instance-of --> PT
  CP -- instance-of --> PT
  CA -. analogous-to .- MR
  P2 -. suggested bridge .-> FE
```

1. **Shared concepts**: an idea lives once, in its home subject, and progress on it reaches every project that borrows it.
2. **Typed paths**: the agent can reason in chains ("A is a prerequisite for B, which is used in C").
3. **Abstraction**: concepts climb to domain-free patterns (`instance-of`). Ideas that share a pattern are linked even when their wording and fields differ.
4. **Similar, not identical**: `analogous-to` records near-matches, with what is alike and what differs.
5. **Suggested bridges**: `brain.py suggest` scores unlinked cross-subject pairs on three signals, shown separately: structure (shared neighbours, Adamic-Adar), text (TF-IDF), and shared patterns. You confirm the real ones.
6. **Semantic re-rank** (on by default): the agent rereads the top candidates and judges meaning (below).
7. **Contextual queries**: a two-hop walk from inside one project, plus its patterns' other instances, pulls in findings from the others. That is where new ideas come from.

### Semantic re-rank

Words and links miss *the same idea in different words*, the usual case across fields. So `brain.py` builds a shortlist (top 15 dedupe matches, top 20 bridges) with each page's gist, aliases and scores, and the agent you already use judges which are real. The agent also gives each new page 3–5 synonym aliases, so later shortlists find it. Verdicts go to `feedback.jsonl`, tagged `reranked`, so `stats` compares precision with and without it.

| Pros | Cons |
|---|---|
| Catches the same idea in different words | Costs tokens: ~500 per new idea, ~1–2k per weekly review (estimates, logged) |
| No install, background service or model download | Judgments vary by agent and model; not perfectly reproducible |
| Nothing leaves the machine beyond the agent you already use | Only as good as the page gists |
| Improves over time as aliases accumulate | The shortlist is still word/structure-based: a match outside the top N is missed |
| Measurable through feedback precision | Ingest is slower |

Turn it off with `"semantic_rerank": {"enabled": false}` in `config.json`, or say "Leon, turn re-rank off". Local embeddings remain a [roadmap](ROADMAP.md) option for very large vaults.

## 5. Advantages

| | |
|---|---|
| Cross-project insight | the main value proposition |
| Compounding | knowledge is compiled once and refined, not re-derived each session |
| Possible token savings | the agent reads the index and a few pages, not the corpus (a hypothesis, measured in §6) |
| Provenance | claims cite their sources; human-written text is never rewritten |
| Persistence | your corrections and learning style carry across sessions |
| No lock-in | plain markdown, any agent, git-friendly |

## 6. Measurement

Verdicts on suggested bridges, ideas and re-rank shortlists go to `feedback.jsonl`, so `stats` reports bridge precision overall, per signal and with versus without re-rank.

Each query and ingest appends to `_brain/metrics/usage.jsonl`: pages read, estimated tokens read (characters ÷ 4) against a read-everything baseline, subjects touched, and whether the operation crossed subjects. Each reindex appends a graph snapshot to `snapshots.jsonl`. `brain.py stats --csv DIR` exports both, for analyzing the savings ratio, the cross-subject rate and graph growth.

**Limitations.** Token savings are unproven, because ingest has an up-front cost and the baseline overstates what a search-based agent would read. Suggested bridges are heuristic. The memory analogies are a design metaphor, not neuroscience.

## 7. Usage

```
vault/
├─ _brain/   BRAIN.md · index.md · log.md · bridges.md · config.json
│            self/ · metrics/ · inbox/ · templates/ · tools/brain.py
└─ <subject>/  <subject> hub.md · projects/ concepts/ entities/ sources/ episodes/ syntheses/
```

1. Copy `_brain/` into an Obsidian vault. In `config.json`, set `owner` and any `frozen_files` (for example a task board).
2. Create each domain with `python3 _brain/tools/brain.py new-subject "<name>"`.
3. Tell your agent: *"Read `_brain/BRAIN.md` and follow its Session start steps."*
4. Talk to it in plain language: "ingest this paper", "what do we know about X?", "new project idea: …", "reindex".

| Command | Purpose |
|---|---|
| `reindex` | rebuild the index, backlinks, pattern instances and bridge candidates (safe to repeat) |
| `lint` | health report |
| `candidates NAME [--gist ...]` | existing pages that may already cover a new idea (run before creating) |
| `suggest [--top N]` | candidate cross-subject links |
| `stats [--csv DIR]` | usage and growth metrics |
| `log-usage …` | record a query or ingest |
| `new-subject NAME` | create a subject folder and hub |
| `highlights [PDF\|folder] [--json] [--write]` | PDF highlight annotations (plus Skim notes and PDF++ links); all count as important, colours mean only what you define; no path = interest ranking |
| `survey` | read-only inventory of an existing folder before adopting it |
| `board [PAGE\|text] [--all]` | read-only: your task-board cards, or the ones related to a page |
| `bridge accept\|reject A B [--rel R] [--reason T]` | records your verdict on a connection; accept adds the link, reject stops it being suggested |
| `idea mark PAGE promising\|tried\|dead` | records how an idea turned out |
| `candidates … --shortlist`, `suggest --shortlist` | compact shortlist for the agent to judge by meaning (semantic re-rank) |
| `rerank bridge keep\|drop A B`, `rerank dedupe NEW PAGE same\|narrower\|broader\|analogous\|new` | records the agent's re-rank verdicts |

The manual walkthrough is in [ONBOARDING.md](ONBOARDING.md).

All commands accept `--root`, `--vault` and `--dry-run`. Python 3.9+, stdlib only. A demo vault is in `example/`; a messy practice folder is in `fixtures/garden-notes/`.

## License

MIT. See [LICENSE](../LICENSE).
