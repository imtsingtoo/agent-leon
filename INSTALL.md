# Installing Leon (instructions for the agent)

You are an AI agent. The user asked you to install Leon and onboard them. Follow these steps in order. Speak plainly: the user should never need to run or understand a command below.

**Rules for the whole install:** nothing leaves this machine, and you never push anything · delete nothing (move it to `_to_delete/` and list it) · move files, never rename them · never edit text the user wrote (add frontmatter and appended sections only) · never touch a file the user freezes · change nothing outside `VAULT`: never create, edit or overwrite global agent files (`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.gemini/GEMINI.md`, IDE-wide rules) · at every **STOP**, wait for the user's yes.

## 1. Locate

1. Ask: *"New vault, or an existing notes folder? Where is it?"* Default to the current folder. Call it `VAULT`. If `VAULT` is the home folder or contains global config folders (`.claude`, `.codex`, `.gemini`, `.config`), **STOP** and ask for a narrower folder.
2. If `VAULT/_brain/BRAIN.md` exists, Leon is already installed. **STOP** and offer an update instead: copy only `_brain/tools/brain.py` and `_brain/templates/` from a fresh copy, and keep everything else.
3. Get Leon into a temporary folder `LEON`, outside the vault:
   ```bash
   LEON="${TMPDIR:-/tmp}/leon" && git clone --depth 1 https://github.com/imtsingtoo/agent-leon.git "$LEON"
   ```
   If git is unavailable, download the repository zip and unpack it there.

## 2. Survey (read-only)

```bash
python3 "$LEON/_brain/tools/brain.py" survey --root "$VAULT"
```

Summarize for the user in five lines or fewer: number of notes, folders, likely task boards, broken links, duplicates. A vault with no notes is a **fresh install**; anything else is an **adoption**.

## 3. Interview (one message, five questions at most)

1. What should I call you? (→ `owner`; pages you write are never rewritten)
2. Which subjects interest you, and which projects are you working on now? (→ subject folders and project pages)
3. Anything I must never touch? Name what the survey flagged, e.g. a task board. (→ `frozen_files` / `frozen_dirs`)
4. How do you like answers (short or detailed, tables or prose), and how do you learn best?
5. (Adoption only) May I reorganize the inside of your folders, if I show you the plan first?

Add this short yes/no after them. Show the table as written:

> **Semantic re-rank** is on by default. When you add an idea, or once a week when Leon suggests links, I also read a short list of similar pages and judge whether they mean the same thing.
>
> | Pros | Cons |
> |---|---|
> | Catches the same idea in different words, common across fields | Costs tokens: about 500 per new idea, 1–2k per weekly review (estimates, logged) |
> | Nothing to install, and nothing leaves your machine beyond the agent you already use | My judgments can vary between models and runs |
> | You can measure it: `stats` compares link precision with and without it | Ingest is a bit slower, and a match outside the shortlist is still missed |
>
> Keep it on? (→ `semantic_rerank.enabled`)

## 4. Back up and install

**STOP** and say what you will do: back up `VAULT`, then add a `_brain/` folder.

```bash
tar -czf "$VAULT/../$(basename "$VAULT")-backup-$(date +%F).tar.gz" -C "$VAULT" .
rsync -a --exclude metrics "$LEON/_brain" "$VAULT/"   # Leon's own sample metrics stay behind
cd "$VAULT"
```

If rsync is missing, copy `_brain/` and skip its `metrics/` folder.

1. Write the interview answers into `_brain/config.json`: `owner`, `frozen_files`, `frozen_dirs`, and `semantic_rerank.enabled` (true unless they said no).
2. If anything is frozen, record its checksums: `shasum -a 256 <files> > _brain/frozen.sha`.
3. Append these two lines to an agent instructions file **inside `VAULT`**: `VAULT/AGENTS.md`, `VAULT/CLAUDE.md` or `VAULT/GEMINI.md`, whichever exists (append, never overwrite). If none exists, create `VAULT/AGENTS.md`. Never touch a global file. If the user asks for Leon everywhere, show them the exact file and lines, and append only after their yes.
   ```markdown
   Before working in this vault, read `_brain/BRAIN.md` and follow its Session start steps.
   Call the knowledge base "Leon".
   ```

## 5. Build

- **Fresh:** run `python3 _brain/tools/brain.py new-subject "<name>"` for each subject. Create a project page for each current project from `_brain/templates/tpl - project.md`: fill every field (today's date, `author: <owner>`) and remove placeholder lines such as `[[concept or source]]`.
- **Adoption:** follow phases 2–6 of `$LEON/docs/ONBOARDING.md` §4. Before moving anything, **STOP**: show the plan as a table (*now → after → why*) and wait for a yes. Then create subjects, move files, add frontmatter, and seed pages for missing link targets. Run `candidates` before creating each page.

## 6. Verify

```bash
python3 _brain/tools/brain.py reindex
python3 _brain/tools/brain.py reindex      # must report 0 page(s) changed
python3 _brain/tools/brain.py lint
shasum -a 256 -c _brain/frozen.sha  # if anything is frozen
```

Fix what lint reports (broken links, orphans, untyped pages) and run it again. Stop only when broken links = 0 and every checksum is `OK`.

## 7. Personalize

Write `_brain/self/communication profile.md` from answer 4 and from how the user has written to you. Write their learning style into `_brain/self/learning trail.md`. Leave the corrections log empty: it fills up as they correct you.

If the vault has highlighted PDFs, run `python3 _brain/tools/brain.py highlights <folder>`. Every highlight counts as important. If it lists several colours with no meanings set, show the user each colour with its sample and ask what it means ("nothing" is a fine answer). Save the answers in `_brain/config.json` → `highlight_colors`. Never guess a colour's meaning.

## 8. Hand over

Tell the user, in a few lines:

1. What you did: subjects, files moved, pages added, lint before → after, where the backup is, and which file got the two pointer lines (e.g. "I added 2 lines to `VAULT/AGENTS.md`; nothing global was touched").
2. Optional, as a suggestion only: version history is their choice (fork the repo to customise Leon; `git init` the vault locally or push it to a **private** repo). Never set it up unless they ask, and never put their notes in a public fork.
3. Re-rank: say whether it's on, and that "Leon, turn re-rank off / on" changes it any time.
4. Five things they can say from now on, each with an example from their own notes:

| Say | Leon does |
|---|---|
| "Leon, ingest …" | files it, links it, generalizes it |
| "Ask Leon: …" | answers from across all subjects, with sources |
| "Leon, new project: …" | creates the project, links what it can borrow |
| "No, I meant …" | logs the correction, never repeats it |
| "Leon, reindex" | tidies links and suggests new bridges |

Leave the temporary copy at `LEON` in place, and tell the user they can remove it.
