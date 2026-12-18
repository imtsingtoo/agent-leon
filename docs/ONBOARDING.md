# Onboarding: from zero to your first interpolation

> **Most people don't need this page.** Tell your agent *"Install Leon from https://github.com/imtsingtoo/agent-leon and onboard me. Follow INSTALL.md."* (see the [README](../README.md)). This is the manual, under-the-hood version of the same steps.

For researchers juggling several projects, in one domain or many. About 15 minutes. Starting fresh? Follow §3 and §5. Have existing notes? Follow §3 and §4. All examples are fictional.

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
| `highlight_colors` | empty by default: every highlight counts as important. Add `{"name", "hex", "role"}` entries only for colours that mean something to you |
| `stale_days` | how old `last_reviewed` may get before lint flags it |
| `semantic_rerank` | on by default: the agent judges a shortlist of close matches by meaning. Costs ~500 tokens per new idea, ~1–2k per weekly review. Set `"enabled": false` to turn it off; [pros and cons](DESIGN.md#semantic-re-rank) |

Append this to an instructions file inside the vault (`AGENTS.md`, `CLAUDE.md`, …), not to a global one such as `~/.claude/CLAUDE.md`:

```markdown
Before working in this vault, read `_brain/BRAIN.md` and follow its Session start steps.
Call the knowledge base "Leon".
```

### Keep your own version (optional, your call)

Leon sets none of this up for you. Pick what fits:

| You want | Do this |
|---|---|
| To customise the tool or schema and still pull updates | Fork `agent-leon` on GitHub and install from your fork |
| Undo history for your notes | `git init` inside the vault, local only (no remote) |
| History plus an off-machine copy | Push the vault to a **private** repository |

> **Keep the tool and your notes apart.** A fork of a public repo is public. Never commit your vault to it.

## 4. Adopting an existing project

Already have a folder of notes? Don't start over: adopt it in place. Example: `garden-notes/`, a messy tomato-blight project (loose notes, a PDF, a meeting note, a task board, links to pages that don't exist, a duplicate review). It ships as `fixtures/garden-notes/`, so you can rehearse on it first.

```mermaid
flowchart LR
  B[0 Back up] --> S[1 Survey<br/>read-only] --> D{2 Decide<br/>you approve} --> F[3 Freeze] --> R[4 Restructure<br/>move, never rename]
  R --> A[5 Annotate<br/>frontmatter only] --> G[6 Grow<br/>seeds, ladder] --> V[7 Verify<br/>before → after] --> P[8 Personalize] --> I[9 First interpolation]
```

| Phase | You say | The agent does | Changes files? |
|---|---|---|---|
| 0 Back up | "Leon, back up garden-notes before anything." | `tar -czf ../garden-notes-backup.tar.gz .` (or `git init` and commit). Nothing is ever deleted after this. | backup only |
| 1 Survey | "Leon, survey this folder. Change nothing." | `brain.py survey` + `lint --dry-run`; reports the mess (below) | no |
| 2 Decide | "Show me the plan." | Proposes subjects, what moves where, what's frozen, what stays; waits for your yes | no |
| 3 Freeze | "Freeze the board." | Adds it to `frozen_files` in `config.json`; records its checksum | config only |
| 4 Restructure | "Go ahead with the moves." | `new-subject` per subject; **moves** files (names unchanged, so links survive); paper folders move whole; duplicates and empty files go to `_to_delete/` for you to review | moves |
| 5 Annotate | (continues) | Adds frontmatter to every page (`type`, `subject`, `author: <you>`, `status`, `gist`); appends `## Connections`; never edits your text | frontmatter + appended sections |
| 6 Grow | (continues) | For each missing link target: `candidates` first, then a seed page; climbs the ladder; seeds patterns only where 2+ pages already show them | new pages |
| 7 Verify | "Leon, verify." | `reindex` twice (second = 0 changes), `lint`, frozen checksums, before → after table | generated blocks |
| 8 Personalize | "Here's how I like answers…" | Fills `self/` (communication profile, corrections, learning trail) from what you say and your existing notes | `self/` |
| 9 Interpolate | "Leon, can I compost the blighted plants?" | Walks project → concept → pattern → other subject; answers with citations; logs usage | log only |

**1 Survey** (real output, abbreviated):

```bash
python3 _brain/tools/brain.py survey --root garden-notes
```
```
## Tree (top level: md / pdf / other)
- compost: 1 / 0 / 0
- tomato-blight: 7 / 1 / 0
## Conventions
- pages: 8; with frontmatter: 0; with `type:`: 0
- links: 7 [[wikilinks]], 0 [markdown](links.md)
- tags: #tomatoes (1)
## Freeze candidates (task boards, plugin-managed pages; confirm and add to config.json)
- tomato-blight/board.md
## Missing link targets (5) — seed-page candidates, most-referenced first
- [[Ana]] · [[Copper spray]] · [[Crop rotation]] · [[Early blight]] · [[Spray schedule]]
## Near-duplicates (1)
- tomato-blight/Review - fungal diseases of tomato.md ~ …(copy).md (0.88)
## Empty files (1) — list for the owner, never delete
- tomato-blight/Untitled.md
## Obsidian ignore filters (avoid these in new page names)
- private/
```

**2 Decide**: the plan the agent proposes:

| Now | After | Why |
|---|---|---|
| `tomato-blight/Blight notes.md` | `gardening/projects/` | the project itself |
| `tomato-blight/Meeting with Ana 2026-03-02.md` | `gardening/episodes/` | dated event |
| `compost/Compost temps.md` | `gardening/concepts/` | reusable idea |
| `tomato-blight/Late blight.md` | `biology/concepts/` | the pathogen belongs to biology (ownership rule) |
| `Review - fungal diseases of tomato.md` | `gardening/sources/<title>/` | source, in its own folder |
| `papers/Leaf spot survey.pdf` | `gardening/sources/Leaf spot survey/` + note | PDF moves whole, gets a reading note |
| `…(copy).md`, `Untitled.md` | `_to_delete/` | for you to review, not deleted |
| `tomato-blight/board.md` | stays, frozen | your working memory |

**6 Grow**: dedupe before each new page:

```bash
python3 _brain/tools/brain.py candidates "Early blight" --gist "fungal leaf spot with brown rings on lower tomato leaves" --top 3
```
```
 0.22  name 0.00  text 0.45  Blight notes (project, gardening)
 0.22  name 0.39  text 0.05  Late blight (concept, biology)
 0.21  name 0.00  text 0.41  Review - fungal diseases of tomato (source, gardening)
```

Decision: **analogous**. Early blight is a new page with `analogous-to: Late blight` (alike: same plant, spreads from debris; differs: a fungus and slow, versus a water mould and fast). Evidence in three pages supports one pattern, *break the carry-over cycle* (late blight survives on debris; rotation and a hot compost pile break it), so the agent seeds it.

**7 Verify**: before → after (real run):

| Check | Before | After |
|---|---|---|
| Broken links | 5 | 0 |
| Orphans | 6 | 0 |
| Pages without `type:` | 8 | 0 |
| Near-duplicates (survey) | 1 | 0 (copy in `_to_delete/`) |
| Board checksum | — | unchanged (`OK`) |
| Second `reindex` | — | 0 pages changed |

**9 First interpolation.** `suggest` now offers *Crop rotation (gardening) ↔ Late blight (biology), same pattern: break the carry-over cycle*. Asked from inside the project, "can I compost the blighted plants?" pulls *Compost temps* from gardening and *Late blight* from biology through the pattern. The answer: only if the pile holds above 55 °C for days; otherwise do what Ana does and bin them.

```
logged query: 5 page(s) read, ~1372 est. tokens vs ~7641 for the whole brain (82.0% less); subjects: biology, gardening
```

**Rules that make adoption safe:** back up first · survey before touching · plan, then wait for a yes · move, never rename · frontmatter and appended sections only on your pages · frozen files untouched · nothing deleted.

## 5. Walkthrough (demo vault)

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

The scores are low because the note and the page share few words. With semantic re-rank on (the default), the agent also reads a shortlist of gists and judges meaning:

```bash
python3 _brain/tools/brain.py candidates "Pickling" --gist "vegetables preserved by lactic acid bacteria in salty brine" --root demo --shortlist
```
```
# re-rank: is “Pickling” already here? — vegetables preserved by lactic acid bacteria in salty brine
- **Fermentation** (concept, chemistry) — Microbes convert sugars into acids, gas or alcohol. · name 0.00 · text 0.14
```

"Bacteria making acid" is the same mechanism as "microbes convert sugars into acids", so the agent records the verdict:

```bash
python3 _brain/tools/brain.py rerank dedupe "Pickling" "Fermentation" narrower --root demo
```
```
dedupe: Pickling → narrower Fermentation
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
reindex: backlinks updated on 6 page(s); index rebuilt; 0 broken link(s) remain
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
logged query: 5 page(s) read, ~1451 est. tokens vs ~6361 for the whole brain (77.2% less); subjects: cooking, gardening
```

**⑥ Read your highlights.** Researchers highlight what they care about, so Leon treats every highlight as **important**. Colours mean nothing unless you say so. The demo paper has nine highlights in four colours:

```bash
python3 _brain/tools/brain.py highlights "demo/chemistry/sources/Kitchen Chemistry Primer" --root demo --top 3
```
```
## chemistry/sources/Kitchen Chemistry Primer/Kitchen Chemistry Primer.pdf — 9 highlight(s): important 9
Colours found, no meanings set (all treated as important). Ask the owner what each colour means, or nothing; save answers in config.json → highlight_colors:
  - red ×3: “The Maillard reaction joins sugars and amino acids above about 140 degrees C.”
  - blue ×2: “1. Browning”
  - purple ×2: “Maillard reaction”
  - yellow ×2: “Caramelization is the browning of sugar alone, without protein.”
- p.1 [blue] 1. Browning  — Section 1
- p.1 [red] The Maillard reaction joins sugars and amino acids above about 140 degrees C.  — Why seared food tastes savoury
- p.1 [red] Dry surfaces brown faster, because water holds the surface at 100 degrees C.
- … 6 more (use --top or --json)
```

Because there are several colours, the agent asks you what each one means; "nothing" is a fine answer. Your answers go into `config.json`, e.g. `{"name": "red", "hex": "#ea5252", "role": "finding"}`, and only then does a colour change how a highlight is used. Either way, the agent proposes claims and terms from your highlights, each cited to its page.

That run is read-only. `--write` files the highlights into the paper's note as a generated **Highlights** block, each with a clickable `[[…pdf#page=N]]` link; re-running replaces only that block. Highlights also act as an interest signal: `suggest` ranks pairs your highlights point at higher, and the query walk prefers them.

```bash
python3 _brain/tools/brain.py highlights "demo/chemistry/sources/Kitchen Chemistry Primer" --root demo --write
python3 _brain/tools/brain.py highlights --root demo --top 3
```
```
# interest: pages your highlights point at most (5 with any)
   9  Kitchen Chemistry Primer (source, chemistry)
   2  Maillard reaction (concept, chemistry)
   1  Caramelization (concept, cooking)
```

| Highlight text comes from | Where |
|---|---|
| the annotation itself (page, colour, comment) | always, stdlib only |
| Ghostscript (`gs`) | if installed: the highlighted words |
| macOS PDFKit (compiled once with `swiftc`) | Mac only: correct spaces between words |

**⑦ Connect it to your work, and grade Leon's connections.** The demo has a task board, `cooking/board.md`, frozen in `config.json`. Leon reads it and never edits it. After answering a question, the agent checks which cards the answer bears on: cards that link to the page or its neighbours, or share its less common words:

```bash
python3 _brain/tools/brain.py board "Maillard reaction" --root demo
```
```
# cards related to Maillard reaction (2 of 6 open card(s); boards are read-only)
- [Doing] Better weeknight steak  — via [[Better weeknight steak]]  (cooking/board.md)
- [To do] Sear test: dry-brined vs wet steak, compare browning  — shared: browning  (cooking/board.md)
```

When a finding implies new work, the agent suggests the card's wording; you add it.

Suggested bridges are only worth something if they're right, so every verdict is recorded. Say "that link is good" or "not useful" and the agent runs:

```bash
python3 _brain/tools/brain.py bridge accept "Vinaigrette" "Emulsions" --rel used-in --reason "mustard is the emulsifier" --root demo
python3 _brain/tools/brain.py bridge reject "Sourdough project" "pH" --reason "too loose" --root demo
python3 _brain/tools/brain.py stats --root demo
```
```
accepted: Vinaigrette → used-in → Emulsions
rejected: Sourdough project ↔ pH; suggest won't propose it again
...
## Interpolation quality (feedback.jsonl: 5 line(s))
- bridges reviewed: 4 (4 had been suggested); precision 50% (2/4)
- precision when a signal fired: structure 50% (2/4), text n/a, pattern n/a, interest 100% (2/2)
- precision with agent re-rank n/a · without 50% (2/4); agent kept 0, dropped 0
- re-rank cost: 1 shortlist(s), ~574 est. tokens read by the agent (~574 each)
- re-rank dedupe verdicts: narrower 1
- review backlog: 5 unreviewed candidate(s) in bridges.md
- ideas: none marked
```

Accepting adds the typed link and a Confirmed line in `bridges.md`; rejecting keeps the pair out of future suggestions. Each verdict stores the scores the pair had, so over time `stats` shows which signal actually predicts a good connection. (The demo includes two verdicts marked `"example": true`.) For project ideas, `idea mark "<project>" promising|tried|dead` records how they turned out.

## 6. Daily loop

| When | You say | What happens |
|---|---|---|
| You read or meet something | "Leon, ingest this paper / my notes" | `candidates` → decision → ladder → links → log |
| You have a question | "Ask Leon …" | index → 2-hop walk + patterns → cited answer, cross-subject ideas, related board cards |
| You've highlighted a paper | "Leon, read my highlights in …" | `highlights` → every highlight counts as important; proposes claims and terms; asks what your colours mean if you use several |
| Leon suggests a connection | "that link is good" / "not useful" | `bridge accept` adds the link; `bridge reject` stops it being suggested; both are scored in `stats` |
| An idea strikes | "Leon, new project: …" | project page with `borrows-from:` across subjects |
| It gets something wrong | "No, I meant …" | logged in `self/corrections log.md`, followed from then on |
| After a batch / weekly | "Leon, reindex" | index, backlinks, pattern instances, bridge candidates |
| Monthly | "Leon, lint" | broken links, orphans, near-duplicates, thin patterns, stale pages |

## 7. Mental model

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

## 8. Measuring value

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
| bridge precision, by signal | how often suggested connections are right, and which signal (structure, text, pattern, highlights) predicts it |
| idea outcomes | how many connection-born ideas you found promising, tried or dropped |

Token figures are estimates (characters ÷ 4); real counts are recorded only when the agent reports them.

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| Broken links after a rename | Don't rename; move instead. If you did, `lint` lists the broken links; rename back or fix the links |
| A link goes to the wrong page | Two files share a name somewhere in the vault; use a path link `[[folder/name\|name]]`. `lint` lists these |
| Pages hidden in Obsidian | Your vault's ignore filters match the name; rename before linking |
| Two pages for one idea | `lint` "possible near-duplicates" → merge (alias), `part-of`, or `analogous-to` |
| `candidates` misses an obvious match | It compares words, not meaning; give a richer `--gist`, add aliases to the existing page |
| Agent skips steps | Ask it to re-read `_brain/BRAIN.md`; add the skipped step to the corrections log so it sticks |
| Highlights listed without text | Install Ghostscript (`gs`); pages, colours and comments are read regardless. Some PDFs have no text for ligatures such as "fi", so a word can come out as "ndings" |
| Want to preview a change | Add `--dry-run` to any command |
