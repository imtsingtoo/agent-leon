# Onboarding: from zero to your first interpolation

For researchers juggling several projects, in one domain or many. About 15 minutes. All examples are fictional.

## 1. What you'll have

```mermaid
flowchart LR
  subgraph vault["your vault"]
    direction LR
    subgraph s1["cooking"]
      P1[Sourdough project]
      PK((Pickling))
    end
    subgraph s2["chemistry"]
      FE((Fermentation))
    end
    P1 -- borrows-from --> FE
    subgraph s3["gardening"]
      P2[Compost project] --> CP((Composting))
    end
    PT{{"pattern: slow transformation by microbes"}}
    PK -- part-of --> FE
    PK & FE & CP -- instance-of --> PT
  end
  AG[agent] -- reads --> vault
  CP -. "suggested bridge" .-> PK
```

Subjects hold your projects; ideas live once and link everywhere; patterns connect ideas across subjects; the agent and `brain.py` keep it tidy and suggest links you haven't made.

## 2. Prerequisites

| Need | Why |
|---|---|
| Python 3.9+ | `brain.py` (stdlib only, nothing to install) |
| An agent that can read/write files and run commands | it does the writing (Claude Code, Codex, Cursor, …) |
| Obsidian (optional) | graph view, backlinks pane, clickable properties |

## 3. Setup

```bash
mkdir -p ~/my-vault                 # or use your existing vault
cp -R leon/_brain ~/my-vault/
cd ~/my-vault
python3 _brain/tools/brain.py new-subject "cooking"
python3 _brain/tools/brain.py new-subject "gardening"
python3 _brain/tools/brain.py reindex
python3 _brain/tools/brain.py lint
```

Edit `_brain/config.json`:

| Key | Set to |
|---|---|
| `owner` | your name; pages you write carry `author: <owner>` and are never rewritten |
| `frozen_files` / `frozen_dirs` | anything the agent must never touch (e.g. `work/board.md`, `board_notes`) |
| `stale_days` | how old `last_reviewed` may get before lint flags it |

Add this to your agent's instructions file (`AGENTS.md`, `CLAUDE.md`, …) at the vault root:

```markdown
Before working in this vault, read `_brain/BRAIN.md` and follow its Session start steps.
Call the knowledge base "Leon".
```

## 4. Walkthrough (demo vault)

Run from the repository root, on a copy so the demo stays clean:

```bash
cp -R example demo
```

**① New material arrives:** you tell the agent, "Leon, ingest my note on pickling." It first checks what already exists:

```bash
python3 _brain/tools/brain.py candidates "Pickling" --gist "vegetables preserved by lactic acid bacteria in salty brine" --root demo --top 3
```
```
 0.07  name 0.00  text 0.14  Fermentation (concept, chemistry)
 0.02  name 0.00  text 0.04  Maillard reaction (concept, chemistry)
 0.01  name 0.00  text 0.02  Caramelization (concept, cooking)
```

**② It decides and climbs the abstraction ladder:**

| Level | Result |
|---|---|
| Dedupe decision | **narrower**: pickling is a kind of fermentation, so it becomes a new page with `part-of: Fermentation` |
| Instance | your note (brine ratio, jar, days) |
| Concept | `cooking/concepts/Pickling.md` |
| Pattern | already exists: *slow transformation by microbes*, so it adds `instance-of:` |

The page the agent writes, `demo/cooking/concepts/Pickling.md`:

```markdown
---
type: concept
subject: cooking
author: assistant
status: seed
confidence: medium
gist: "Vegetables preserved in salty brine by lactic acid bacteria."
part-of:
  - "[[Fermentation]]"
instance-of:
  - "[[Slow transformation by microbes]]"
created: 2026-01-25
updated: 2026-01-25
last_reviewed: 2026-01-25
---
**Gist:** salt keeps bad microbes out; lactic acid bacteria sour the vegetables over days.

## Connections
- [[Fermentation]] — the general mechanism (narrower case).
```

**③ Consolidate ("sleep"):**

```bash
python3 _brain/tools/brain.py reindex --root demo
```
```
reindex: backlinks updated on 3 page(s); index rebuilt; 0 broken link(s) remain
```

The pattern page now lists its instances across three subjects:

```
- **chemistry**: [[Fermentation]] — Microbes convert sugars into acids, gas or alcohol.
- **cooking**: [[Pickling]] — Vegetables preserved in salty brine by lactic acid bacteria.
- **gardening**: [[Composting]] — Microbes break garden waste down into humus.
```

**④ A bridge you didn't make:**

```bash
python3 _brain/tools/brain.py suggest --root demo --top 3
```
```
 1.00 [structure 0.00 · text 0.00 · pattern 1]  Fermentation (chemistry)  <->  Composting (gardening)  | same pattern: Slow transformation by microbes
 1.00 [structure 0.00 · text 0.00 · pattern 1]  Pickling (cooking)  <->  Composting (gardening)  | same pattern: Slow transformation by microbes
 1.00 [structure 1.00 · text 0.00 · pattern 0]  Vinaigrette (cooking)  <->  Emulsions (chemistry)  | 'Emulsions' mentioned in Vinaigrette without a link
```

Nothing is linked automatically: you (or the agent, with your OK) confirm the real ones in `_brain/bridges.md`.

**⑤ Interpolate from inside a project.** Ask: "Leon, my compost smells sour. Why?"

```mermaid
flowchart LR
  Q["Compost project"] --> C((Composting)) -- instance-of --> PT{{slow transformation by microbes}}
  PT --> PK((Pickling)) --> A["sour = acid from bacteria<br/>working without air"]
  A --> T["transfer: turn the pile<br/>to let air in"]
```

The answer comes from cooking, not gardening: in pickling, sourness means bacteria working without air. So the pile is too wet or compacted, and turning it lets air back in. The agent logs which pages it read:

```bash
python3 _brain/tools/brain.py log-usage --root demo --op query --pages "index;Compost project;Composting;Slow transformation by microbes;Pickling" --hops 2 --summary "why does my compost smell sour?"
```
```
logged query: 5 page(s) read, ~1438 est. tokens vs ~6284 for the whole brain (77.1% less); subjects: cooking, gardening
```

## 5. Daily loop

| When | You say | What happens |
|---|---|---|
| You read or meet something | "Leon, ingest this paper / my notes" | `candidates` → decision → ladder → links → log |
| You have a question | "Ask Leon …" | index → 2-hop walk + patterns → cited answer, cross-subject ideas |
| An idea strikes | "Leon, new project: …" | project page with `borrows-from:` across subjects |
| It gets something wrong | "No, I meant …" | logged in `self/corrections log.md`, followed from then on |
| After a batch / weekly | "Leon, reindex" | index, backlinks, pattern instances, bridge candidates |
| Monthly | "Leon, lint" | broken links, orphans, near-duplicates, thin patterns, stale pages |

## 6. Mental model

| Page type | Holds |
|---|---|
| `source` | raw material (paper, book), never edited |
| `episode` | dated event: meeting, reading session |
| `concept` / `entity` | one idea / one person, tool or dataset |
| `synthesis` | integrated view across pages |
| `project` | goal + what it `borrows-from` |
| `pattern` | domain-free abstraction with instances in 2+ places |
| `hub` | per-subject table of contents |

| Relation | Meaning |
|---|---|
| `part-of` | narrower case of |
| `instance-of` | concrete case of a pattern |
| `analogous-to` | similar, not identical; body needs `alike:` and `differs:` |
| `prerequisite-for` / `used-in` | learning order / application |
| `supports` / `contradicts` | evidence for / against |
| `borrows-from` | project draws on this |

**Status:** seed → growing → evergreen (projects: idea → active → paused → done). **Authorship:** pages with `author: <owner>` are yours; the agent only adds frontmatter, Connections and generated blocks. **Frozen files** are never touched. **Nothing is deleted.**

## 7. Measuring value

```bash
python3 _brain/tools/brain.py stats --root demo
python3 _brain/tools/brain.py stats --root demo --csv demo-out
```

| Look at | Tells you |
|---|---|
| savings ratio over time | whether index-first reading stays cheaper as the vault grows |
| cross-subject rate | how often answers draw on 2+ subjects (interpolation in practice) |
| `cross_subject_links`, patterns per snapshot | whether the graph is getting more connected |
| `candidates` runs vs new pages | how often dedupe prevented a duplicate |

Token figures are estimates (characters ÷ 4); real counts are recorded only when the agent reports them.

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| Broken links after a rename | Don't rename; move instead. If you did, `lint` lists the broken links; rename back or fix the links |
| A link goes to the wrong page | Two files share a name somewhere in the vault; use a path link `[[folder/name\|name]]`. `lint` lists these |
| Pages hidden in Obsidian | Your vault's ignore filters match the name; rename before linking |
| Two pages for one idea | `lint` "possible near-duplicates" → merge (alias), `part-of`, or `analogous-to` |
| `candidates` misses an obvious match | It compares words, not meaning; give a richer `--gist`, add aliases to the existing page |
| Agent skips steps | Ask it to re-read `_brain/BRAIN.md`; add the skipped step to the corrections log so it sticks |
| Want to preview a change | Add `--dry-run` to any command |
