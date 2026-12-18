# Leon

**A knowledge base your AI agent keeps for you, so that research in one project sparks ideas in another.**

![License: MIT](https://img.shields.io/badge/license-MIT-blue) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Dependencies: none](https://img.shields.io/badge/dependencies-stdlib%20only-brightgreen)

Leon turns a folder of markdown notes (an Obsidian vault, or any folder) into a linked memory. Your agent stores each idea once, links it to every project that uses it, and finds connections across subjects. It is named after Leonardo da Vinci, whose notebooks mixed anatomy, hydraulics and art on the same page and reasoned by analogy across them.

## Install

Open your agent in your notes folder (or an empty one) and say:

> **Install Leon from https://github.com/imtsingtoo/agent-leon and onboard me. Follow INSTALL.md.**

| Agent | How |
|---|---|
| Claude Code, Codex, Gemini CLI, OpenCode | paste the line above in the vault folder |
| Cursor, Windsurf, other IDE agents | open the vault folder, paste the line in agent mode |
| Any agent that can read files and run commands | same line; it fetches [INSTALL.md](INSTALL.md) and follows it |

Prefer to do it by hand, or want to see what happens under the hood? Read [docs/ONBOARDING.md](docs/ONBOARDING.md).

## What happens next

```mermaid
flowchart LR
  A[asks 5 questions] --> B[backs up your folder] --> C{new or existing?}
  C -- new --> D[creates your subjects]
  C -- existing --> E[shows a plan,<br/>waits for your yes] --> F[reorganizes,<br/>links, fills gaps]
  D & F --> G[checks: 0 broken links,<br/>frozen files unchanged] --> H[first cross-subject idea]
```

1. **Asks five questions:** your name, your subjects and projects, what it must never touch, and how you like to learn and get answers.
2. **Backs up** your folder before changing anything.
3. **Existing notes:** it surveys them read-only and shows you a plan. Nothing moves until you say yes.
4. **Freezes** what you name (e.g. a task board) and proves it stayed unchanged.
5. **Hands over** with five things you can say, using examples from your own notes.

Nothing is deleted, your own writing is never rewritten, and nothing leaves your machine.

## Use it

| You say | Leon does |
|---|---|
| "Leon, ingest this paper / my notes" | checks what already exists, files it, links it, generalizes it into patterns |
| "Ask Leon: …" | answers from across all your subjects, citing pages, and says which cards on your task board it bears on (it never edits the board) |
| "Leon, read my highlights in …" | treats everything you highlighted as important: proposes claims and terms from it and ranks those pages higher; asks what your colours mean, if you use several |
| "That link is good" / "not useful" | records your verdict; `stats` shows how often Leon's suggested connections are right |
| "Leon, new project: …" | creates the project and links what it can borrow from other subjects |
| "No, I meant …" | logs the correction and follows it from then on |
| "Leon, reindex" | rebuilds links and suggests bridges you haven't made |
| "Leon, lint" | health check: broken links, duplicates, stale pages |
| "Leon, turn re-rank off / on" | semantic re-rank (on by default): the agent rereads close matches to catch the same idea in different words; [pros and cons](docs/DESIGN.md#semantic-re-rank) |

## How it works

```mermaid
flowchart LR
  subgraph cook["cooking"]
    P1[Sourdough project]
  end
  subgraph chem["chemistry"]
    FE((Fermentation))
  end
  subgraph garden["gardening"]
    P2[Compost project]
    CP((Composting))
  end
  PT{{"pattern: slow transformation by microbes"}}
  P1 -- borrows-from --> FE
  P2 -- borrows-from --> CP
  FE -- instance-of --> PT
  CP -- instance-of --> PT
  P2 -. suggested bridge .-> FE
```

- **One idea, one page.** Before writing a new page, the agent checks for an existing one: same, narrower, analogous, or new.
- **Typed links:** `borrows-from`, `part-of`, `instance-of`, `analogous-to`, `supports`, `contradicts`, and more.
- **Abstraction:** concepts climb to domain-free *patterns*, so a gardening question can be answered with what you learned about cooking.
- **Suggested bridges:** a stdlib-only script scores unlinked pairs across subjects on structure, text, and shared patterns. You confirm the real ones.
- **It remembers you:** your corrections and preferences are read at the start of every session.

The full design (architecture, operations, measurement, limitations) is in [docs/DESIGN.md](docs/DESIGN.md).

## Why Leon

| | |
|---|---|
| Cross-project insight | ideas move between your projects and domains |
| Compounding | knowledge is compiled once and refined, not re-derived every session |
| Possible token savings | the agent reads an index and a few pages, not everything (measured, not assumed) |
| Provenance | claims cite sources; your text is never rewritten |
| No lock-in | plain markdown, any agent, works with git |

## Docs

| | |
|---|---|
| [INSTALL.md](INSTALL.md) | what your agent follows during install |
| [docs/ONBOARDING.md](docs/ONBOARDING.md) | manual setup, adopting an existing project, a 15-minute walkthrough |
| [docs/DESIGN.md](docs/DESIGN.md) | the paper: why, architecture, interpolation, measurement, command reference |
| [_brain/BRAIN.md](_brain/BRAIN.md) | the rules your agent follows inside your vault |
| [docs/ROADMAP.md](docs/ROADMAP.md) | future scope: ideas not built yet |

## Updating

Say: **"Update Leon from https://github.com/imtsingtoo/agent-leon."** The agent replaces only the tool and templates; your notes, settings and memory stay as they are.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Examples must be fictional.

## License

MIT. See [LICENSE](LICENSE).
