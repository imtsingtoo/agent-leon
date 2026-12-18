---
aliases:
  - Brain schema
type: schema
subject: global
author: assistant
status: growing
confidence: high
gist: "Rules and workflows for this Leon brain: layout, page format, links, and the ingest / query / reindex / capture / lint / project workflows."
related:
  - "[[index]]"
  - "[[log]]"
  - "[[bridges]]"
  - "[[communication profile]]"
  - "[[corrections log]]"
  - "[[learning trail]]"
created: 2026-01-01
updated: 2026-01-01
last_reviewed: 2026-01-01
---
# Leon — schema

**Leon** is a personal research brain: an LLM-maintained wiki of linked markdown pages that sits in an Obsidian vault and is modelled on how memory works. This file is the rulebook for any agent (or person) maintaining it. Its core principle: **raw sources stay as they are**, an agent maintains the wiki on top, and fixed workflows keep it consistent.

"The owner" below means the human whose brain this is. Their `author:` value is set in `_brain/config.json` (`"owner"`).

## Session start (every agent, every session, before anything else)

1. Read [[communication profile]] (how the owner writes and wants answers), [[corrections log]] (rules from past corrections) and the patterns at the top of [[learning trail]] (how the owner learns).
2. **Active corrections override any default**, including this file's defaults and your own habits.
3. Use [[index]] to find what you need.

## Hard rules

1. **Frozen files are never modified, moved or renamed.** List them in `config.json` (`frozen_files`, `frozen_dirs`), e.g. a task board and its card notes. You may link *to* them. Suggest changes to them in chat instead.
2. **Never rewrite, condense or delete the owner's text.** Every page has `author:`.
   - `author: <owner>` (the owner wrote or co-wrote the body): only add frontmatter, append sections (`## Connections`, the generated `## Backlinks`) or append dated updates.
   - `author: assistant`: the agent may update the body freely, keeping it accurate and sourced.
   - If the owner writes into an assistant page, it becomes the owner's.
3. **Delete nothing.** Move unwanted files to a dated folder and say so.
4. **File names are identities.** Obsidian resolves `[[links]]` by file name across the whole vault, case-insensitively, so names must stay unchanged and unique vault-wide (attachments too). Moving a file between folders is safe; renaming it is not. If a name already exists elsewhere in the vault, link with a path: `[[subject/concepts/name|name]]`. Avoid `: / \ # ^ [ ] |` in names, and anything your vault's ignore filters hide.
5. **Plan before drastic changes** (several moves or new pages at once): propose, get a yes, then act.
6. **Raw material is immutable:** PDFs, annotations, drawings. Paper folders move as one unit.

## How the brain maps to memory

| Brain part | Job | Here |
|---|---|---|
| Hippocampus (episodic) | what happened, when | `episodes/` in each subject + [[log]] |
| Neocortex (semantic) | stable ideas, free of when learned | `concepts/` |
| Entity memory | people, tools, datasets, places | `entities/` |
| Sensory input | raw material, never edited | `sources/` (one folder per paper/book/video: file + reading note) |
| Association cortex | many memories combined into understanding | `syntheses/` |
| Schemas (abstraction) | domain-free shapes shared by many memories | `_brain/patterns/` |
| Prefrontal (goals, plans) | what you're building and what it draws on | `projects/` |
| Synapses | typed, weighted connections | `[[wikilinks]]` + typed relation properties |
| Working memory | what you're doing right now | your task board (frozen; the brain only reads it) |
| Social memory / habit learning | how the owner talks, and mistakes not to repeat | [[communication profile]], [[corrections log]] |
| Metacognition | how the owner learns | [[learning trail]] |
| Sleep | replay and consolidate | **Reindex** |
| Synaptic pruning | drop weak or wrong connections | **Lint** |
| Spreading activation | recall by association | **Query** |

## Layout

```
<brain root>/
├─ _brain/            BRAIN.md, config.json, index.md, log.md, bridges.md, patterns/, self/, inbox/, templates/, metrics/, tools/brain.py
└─ <subject>/         one folder per interest (create with `brain.py new-subject NAME`)
   ├─ <subject> hub.md
   ├─ projects/  concepts/  entities/  sources/  episodes/  syntheses/
```

**Subjects are interests; projects go inside them as they come.**

**Ownership rule (this is the interpolation):** a general idea lives once, in the subject that owns the discipline. Projects and pages in other subjects link to it rather than re-explaining it. One concept page, many subjects pointing at it. Ideas that join two subjects get a line in [[bridges]].

## Page format

```yaml
type: concept | entity | source | episode | synthesis | hub | project | pattern | self
subject: cooking                # folder that owns it, or global
author: owner | assistant       # who wrote the body ("owner" = value in config.json)
status: seed | growing | evergreen    # projects: idea | active | paused | done
confidence: low | medium | high
gist: "one sentence"            # shown in index.md
sources: ["[[...]]"]            # evidence
related: ["[[...]]"]            # untyped association
supports: []                    # typed synapses: lists of "[[links]]"
contradicts: []
part-of: []
used-in: []
prerequisite-for: []
instance-of: []                 # the domain-free pattern(s) this is a case of
analogous-to: []                # similar-not-identical idea elsewhere; body needs "alike:" and "differs:" lines
borrows-from: []                # projects: ideas/papers/tools applied, from any subject
outputs: []                     # projects: what it produced
created: YYYY-MM-DD
updated: YYYY-MM-DD             # last content change
last_reviewed: YYYY-MM-DD       # last check that it is still true
```

Links in frontmatter must be quoted (`"[[X]]"`). Obsidian then shows them as clickable properties and counts them in graph view.

The body has a one-line **Gist**, the explanation (intuition first, then formalism), a `## Connections` section of hand-written links with reasons, and finally the generated `## Backlinks` block. That block is fenced by the HTML comments `backlinks:start` and `backlinks:end` on their own lines; never edit inside it.

**Status lifecycle:** seed → growing → evergreen. Link strength: links repeated across pages and typed relations are strong synapses. Backlink counts show strength.

## Workflows

### 1. Ingest (new paper, meeting, note, idea)
1. Locate the item: `_brain/inbox/`, a file the owner names, or text pasted in chat.
2. Pick its subject (ownership rule) and type. Raw material goes to `sources/<Title>/`; meetings and journals go to `episodes/`.
   - **PDF with highlights:** the owner's highlights are their interest signal; read them first with `brain.py highlights "<pdf or folder>"` (page, colour, text, comment; read-only).
     - **Highlighted = important.** Don't infer meaning from colour. Each highlight raises the page's interest and becomes a *candidate* claim or term that you propose, cited to its page (`[[file.pdf#page=N]]`); run `candidates` before seeding a concept.
     - **Several colours, no meanings set:** the tool lists each colour with a sample. Ask the owner what each means; "nothing" is a valid answer. Save the answers in `config.json` → `highlight_colors` (`{"name", "hex", "role"}`). Only then handle a colour by its role.
     - With the owner's OK, `--write` files the highlights into the source note as a generated **Highlights** block with page links; re-running replaces only that block.
     - Note in the [[learning trail]] what the owner tends to highlight.
3. **Dedupe before creating anything.** Run `brain.py candidates "<name>" --gist "<one line>"` and read the top 3–5 pages. **If semantic re-rank is on** (`config.json` → `semantic_rerank.enabled`, the default), run it with `--shortlist` instead: read only the gists and aliases it lists, so a page with the same idea in different words isn't missed, and record your verdict with `brain.py rerank dedupe "<new>" "<page>" <verdict>`. Decide for each new idea:
   - **same**: grow that page (add the new name as an alias), don't create a new one;
   - **narrower**: new page with `part-of:` the broader one;
   - **analogous**: new page with `analogous-to:` and "alike:" / "differs:" lines;
   - **new**: nothing close exists.

   Record the decision and the candidates in [[log]].
4. Write the page with frontmatter. With re-rank on, give it up to `aliases_per_page` (default 5) `aliases:`: synonyms, abbreviations and the words another field would use. Aliases are how the next shortlist finds it.
5. Update every concept, entity, method or person it touches (append a dated, cited bullet), or create a seed page. Add typed relations where they are clear.
6. **Climb the abstraction ladder** for each new idea:
   - **instance**: the specific case (this source, this setup), which stays in the source, episode or project;
   - **concept**: the general mechanism, on a concept page in the subject that owns it;
   - **pattern**: the domain-free shape, in `_brain/patterns/`. Link the concept with `instance-of:`. Run `candidates` on the pattern too. Create a pattern only when it has instances in 2+ places; until then, note it as a candidate in the log.
7. If it contradicts a page, don't overwrite: add `contradicts:` and a dated note on both, and tell the owner.
8. If it joins two subjects, add a [[bridges]] line. Add new pages to their subject hub.
9. If it is the owner's own note or came from a learning session, add a [[learning trail]] entry. If it relates to a project, update that project's `borrows-from:` and log.
10. Update `updated` and `last_reviewed` on every page you touched.
11. Move the inbox file to its home (don't delete it), append to [[log]], and run `brain.py reindex`.
12. Suggest (never make) changes to frozen files, such as new tasks for the board.
13. **Log usage:** `brain.py log-usage --op ingest --pages "<pages you actually read>" --written "<pages you wrote>" --new-links N --summary "<item>"`.

### 2. Query (answer from the brain)
1. Read [[index]], then the relevant hubs.
2. Spreading activation: open the best-matching pages, then follow links and backlinks **two hops** out, preferring typed relations, evergreen or high-confidence pages, and pages the owner's highlights point at (`brain.py highlights` with no path ranks them by interest).
3. **Interpolate:** from each page you hit, follow `instance-of:` to its pattern and `analogous-to:` links, and look at sibling instances in *other* subjects. Propose concrete transfers ("X in subject A suggests trying Y here").
4. Answer with citations to pages. Say what is seed or low confidence.
   **Relate it to the owner's work:** run `brain.py board "<main page or topic>"`. If cards come back, say which ones the answer bears on ("this matters for your card *Sear test* in To do"). If a finding implies new work, suggest a card's wording in chat. Boards are read-only: never add, move or tick a card yourself.
5. Offer to file a durable answer as a `syntheses/` page.
6. **Log usage:** `brain.py log-usage --op query --pages "<every page you actually read, index included>" --hops N --summary "<short question>"`. List only pages you really opened; the tool computes the token estimates.

### 3. Reindex ("sleep", after a batch of work or weekly)
1. Replay [[log]] since the last reindex.
2. Consolidate: merge duplicates (keep the older name and add the other as an alias), and promote seed → growing → evergreen.
3. Run `brain.py reindex`. It regenerates [[index]], rebuilds every Backlinks block, and writes scored candidate links into the **Candidates (unreviewed)** section of [[bridges]].
4. Review the candidates with the owner. Candidates never auto-link. **With re-rank on**, first run `brain.py suggest --shortlist`, judge each pair from its gists, and record `brain.py rerank bridge keep|drop "<A>" "<B>" --reason "…"`. Dropped pairs are hidden from the owner; show only the kept ones. **Record every verdict, because these labels measure whether interpolation works:**
   - Good connection → `brain.py bridge accept "<A>" "<B>" --rel <relation> --reason "<why>"`. This adds the typed link, writes a Confirmed line in [[bridges]], and logs the scores the pair had.
   - Not useful → `brain.py bridge reject "<A>" "<B>" --reason "<why>"`; `suggest` never proposes it again.
   - Same when the owner says it in passing ("that link is good", "no, unrelated"). For a project idea that came out of a connection: `brain.py idea mark "<project>" promising|tried|dead`.
   - `brain.py stats` reports precision (accepted / reviewed), which signal predicted the accepted ones, the review backlog and idea outcomes.
5. Log `## [date] reindex | …`.

### 4. Capture (continuous)
Triggers: the owner corrects a response or states a preference ("don't do X", "I meant Y", "stop…", "always…", "never…").
1. Before continuing, append an entry to [[corrections log]]: a verbatim quote, then **Rule**, **Scope** and **Status: active**.
2. If it conflicts with an older entry, mark the old one `superseded by C-0xx`. Never delete it.
3. If it is about style, add or refine a dated bullet in [[communication profile]].
4. Tell the owner in one line ("Noted as C-007: …"), log it, and follow the rule from then on.
5. When the owner explains something back in their own words, or a learning session ends, add a [[learning trail]] entry.

### 5. Lint ("pruning", monthly)
1. Run `brain.py lint`. It reports broken and ambiguous links, orphans, duplicate names, stale pages, seeds, pages missing `author:`, untyped pages, and corrections entries missing a Rule or Scope.
2. Fix broken links with seed pages (or typo fixes, in assistant pages only), give orphans an inbound link, and re-check stale pages.
3. Log `## [date] lint | …`.

### 6. New project (whenever the owner mentions an idea)
1. Pick the subject that owns the project's main discipline; ask in one line if unclear.
2. Create `<subject>/projects/<Name>.md` from `templates/tpl - project.md` (`status: idea` unless already active).
3. Fill `borrows-from:` with concepts, sources and tools **from any subject**, creating seed pages for anything missing. This is where interpolation happens.
4. Add it to the subject hub, add a bridges line if it borrows across subjects, log it, and reindex.

## Semantic re-rank (on by default)

`brain.py` finds candidates by shared words and links, which misses the same idea in different words. With re-rank on, the agent reads a compact shortlist (gists, aliases, scores) and judges meaning. Turn it off when the owner says "Leon, turn re-rank off": set `semantic_rerank.enabled` to `false` (and back on when asked), then confirm in one line.

## Metrics

The design makes claims (index-first retrieval reads less, links make subjects meet). Metrics let the owner test them with data instead of taking them on faith.

- `_brain/metrics/usage.jsonl`: one JSON line per operation. Fields:
  - `ts`, `operation` (ingest | query | reindex | lint | suggest | capture | new-project), `agent` (a generic label), `summary` (short, the owner may redact)
  - `pages_read`, `pages_written`: page names
  - `est_tokens_read`: estimated tokens of the pages actually read
  - `est_tokens_vault`: estimated tokens of every brain page, the "read everything" baseline
  - `est_tokens_saved` = vault − read
  - `hops` (link distance walked), `subjects_touched`, `cross_subject` (true if 2+ subjects), `new_links`, `duration_s`
  - `actual_input_tokens`, `actual_output_tokens`: real counts **only** when the agent knows them; otherwise null. Never invent them.
  - `notes`, and `example: true` on demo data.
- `_brain/metrics/snapshots.jsonl`: one line per reindex with page counts by type, status and subject, plus link, typed-relation, cross-subject-link, orphan and broken counts, and the vault token size. Charting it shows how the graph grows.
- `_brain/metrics/feedback.jsonl`: one line per verdict, the labels for interpolation quality. A bridge line has `kind: bridge`, `decision` (accept | reject), `a`, `b`, `subjects`, `rel`, `reason`, and the scores the pair had when judged (`score`, `structure`, `text`, `pattern`, `interest`, `suggested`). An idea line has `kind: idea`, `decision` (promising | tried | dead) and `page`. The latest verdict on a pair wins.
- **Estimates are characters ÷ 4**, a rough rule of thumb for English text. They compare like with like (pages read vs all pages), but they are not billing numbers, and they leave out the agent's own prompt, the conversation and the answer.
- `reindex`, `lint` and `suggest` log themselves, with null token estimates, because a local script spends no LLM tokens. Agents log query, ingest, capture and new-project.
- `brain.py stats` summarises: operations per type, median and mean tokens read vs the baseline, the pooled savings ratio, the cross-subject rate, links added, growth across snapshots, and interpolation quality: bridge precision (accepted ÷ reviewed), precision for each signal when it fired, the unreviewed backlog and idea outcomes. `--csv DIR` exports `usage.csv`, `snapshots.csv` and `feedback.csv` for analysis.

## Tool

`_brain/tools/brain.py`, python3 stdlib only. Commands: `reindex` (also writes pattern instance lists), `lint` (also flags near-duplicates, thin patterns, analogies missing alike/differs), `candidates NAME [--gist] [--pattern]`, `links`, `stats [--csv DIR] [--pages-table]` (usage, graph growth, interpolation quality), `suggest [--write] [--top N]` (boosts pairs the owner's highlights point at; skips rejected pairs), `bridge accept|reject A B [--rel R] [--reason T]`, `idea mark PAGE promising|tried|dead`, `board [PAGE|text] [--all]` (read-only: task-board cards, or those related to a page), `candidates … --shortlist` / `suggest --shortlist` + `rerank bridge|dedupe …` (semantic re-rank: the agent judges meaning; on by default, `semantic_rerank.enabled` in config.json), `highlights [PDF|folder] [--json] [--write]` (PDF highlight annotations, Skim notes and PDF++ links; every highlight counts as important; no path = interest ranking), `survey`, `new-subject NAME`, `log-usage …`. Options: `--root`, `--vault`, `--dry-run`. Links resolve the way Obsidian does: vault-wide, case-insensitive, with `[[folder/name]]` matched by path. Aliases are not followed. Generated index and backlink entries use path links automatically when a name is ambiguous. The tool never writes frozen files, templates, inbox or `_to_delete`; `board` only reads.
