#!/usr/bin/env python3
"""brain.py - maintenance tool for a Leon brain (python3 stdlib only, no dependencies).

Usage (run from anywhere; add --dry-run to any command to write nothing):
    python3 _brain/tools/brain.py reindex   # rebuild Backlinks blocks + regenerate index.md
    python3 _brain/tools/brain.py lint      # report orphans, broken links, stale/seed pages, duplicates
    python3 _brain/tools/brain.py links     # list every broken link (used for before/after baselines)
    python3 _brain/tools/brain.py suggest   # candidate cross-subject links (--write puts them in bridges.md)
    python3 _brain/tools/brain.py new-subject "NAME"   # scaffold a subject folder + hub
    python3 _brain/tools/brain.py candidates "NAME" [--gist ...]   # existing pages that may already cover NAME
    python3 _brain/tools/brain.py survey --root DIR   # read-only inventory of an existing folder before adopting
    python3 _brain/tools/brain.py stats     # usage metrics + graph growth (--csv DIR to export, --pages-table for counts)
    python3 _brain/tools/brain.py log-usage --op query --pages "A;B" --summary "..."   # record one operation
    Options: --root DIR (folder containing _brain/), --vault DIR (Obsidian vault root), --dry-run

Rules it follows (see _brain/BRAIN.md):
  * Links are Obsidian [[wikilinks]], resolved like Obsidian: vault-wide, case-insensitive,
    [[folder/name]] by path suffix. Aliases are NOT followed (Obsidian doesn't either).
  * It NEVER writes to frozen files/folders listed in _brain/config.json (e.g. a task board).
  * It only touches the region between <!-- backlinks:start --> and <!-- backlinks:end -->
    at the end of a page, and the region between <!-- index:start --> / <!-- index:end --> in index.md.
"""
import html
import json
import math
import os
import plistlib
import re
import shutil
import subprocess
import sys
import contextlib
import datetime
import difflib
import io
import hashlib
import tempfile
import unicodedata
import zlib
from collections import Counter, defaultdict

DEFAULT_CONFIG = {
    "owner": "owner",            # value of `author:` on pages the human wrote
    "frozen_files": [],          # paths relative to the brain root that are never written (e.g. "work/board.md")
    "frozen_dirs": [],           # folder names whose files are never written (e.g. "board_notes")
    "skip_dirs": ["templates", "Templates", "_to_delete", "inbox"],
    "stale_days": 90,
    "frozen_label": "frozen",    # heading used for frozen pages in index.md
    # The agent re-reads a small shortlist and judges meaning (catches same idea, different words).
    "semantic_rerank": {"enabled": True, "shortlist": 15, "bridge_candidates": 20, "aliases_per_page": 5},
}

# Set by configure(); module-level so helpers stay short.
ROOT = BRAIN = INDEX = VAULT = None
CFG, OWNER, PROTECTED_FILES, PROTECTED_DIRS, SKIP_DIRS, STALE_DAYS = {}, "owner", set(), (), (), 90
DRY_RUN = False


def configure(root=None, vault=None, dry_run=False):
    """Point the tool at a brain. root = folder that contains _brain/ (default: two levels above
    this file). vault = Obsidian vault root used for link resolution (default: the nearest folder
    at or above root that has .obsidian/, else root)."""
    global ROOT, BRAIN, INDEX, VAULT, CFG, OWNER, PROTECTED_FILES, PROTECTED_DIRS, SKIP_DIRS, STALE_DAYS, DRY_RUN, HL_COLORS
    ROOT = os.path.abspath(root or os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    BRAIN = os.path.join(ROOT, "_brain")
    INDEX = os.path.join(BRAIN, "index.md")
    CFG = dict(DEFAULT_CONFIG)
    cfg_path = os.path.join(BRAIN, "config.json")
    if os.path.exists(cfg_path):
        with open(cfg_path, encoding="utf-8") as fh:
            CFG.update(json.load(fh))
    OWNER = CFG["owner"]
    PROTECTED_FILES = {os.path.normpath(p) for p in CFG["frozen_files"]}
    PROTECTED_DIRS = tuple(CFG["frozen_dirs"])
    SKIP_DIRS = tuple(CFG["skip_dirs"])
    STALE_DAYS = int(CFG["stale_days"])
    HL_COLORS = CFG.get("highlight_colors") or DEFAULT_HL_COLORS
    VAULT = os.path.abspath(vault) if vault else find_vault(ROOT)
    DRY_RUN = dry_run


def find_vault(root):
    d = root
    while True:
        if os.path.isdir(os.path.join(d, ".obsidian")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return root
        d = parent


def write_file(path, text):
    """Single write path: honours --dry-run and never touches frozen files."""
    if is_protected(path):
        raise RuntimeError(f"refusing to write frozen file {rel(path)}")
    if DRY_RUN:
        print(f"[dry-run] would write {rel(path)}")
        return
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


BRAIN_TYPES = ("self", "hub", "concept", "entity", "source", "episode", "synthesis",
               "note", "moc", "project", "pattern", "schema", "log", "index")
NO_BACKLINK_FILES = {"index.md", "log.md"}  # inside _brain/

BL_START, BL_END = "<!-- backlinks:start -->", "<!-- backlinks:end -->"
IX_START, IX_END = "<!-- index:start -->", "<!-- index:end -->"
LINK_RE = re.compile(r"!?\[\[([^\]\n]+?)\]\]")
FENCE_RE = re.compile(r"```.*?```", re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")


# ---------------------------------------------------------------- helpers
def rel(p):
    return os.path.relpath(p, ROOT)


def is_protected(path):
    r = rel(path)
    return r in PROTECTED_FILES or any(part in PROTECTED_DIRS for part in r.split(os.sep))


def is_skipped(path):
    return any(part in SKIP_DIRS for part in rel(path).split(os.sep))


AGENT_FILES = {"AGENTS.md", "CLAUDE.md", "GEMINI.md"}  # agent instructions at the root, not notes


def walk_files():
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for f in files:
            if f.startswith(".") or (d == ROOT and f in AGENT_FILES):
                continue
            yield os.path.join(d, f)


def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def split_frontmatter(text):
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end != -1:
            nl = text.find("\n", end + 4)
            nl = len(text) if nl == -1 else nl + 1
            return text[4:end], text[nl:]
    return "", text


def parse_frontmatter(fm):
    """Tiny YAML subset: `key: value`, `key:` followed by `  - item` lists."""
    data, key = {}, None
    for line in fm.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if m and not line.startswith(" "):
            key, val = m.group(1), m.group(2).strip()
            if val in ("", "[]"):
                data[key] = []
            else:
                data[key] = val.strip("\"'")
        elif key and line.lstrip().startswith("- "):
            if not isinstance(data.get(key), list):
                data[key] = [] if data.get(key) in (None, "") else [data[key]]
            data[key].append(line.lstrip()[2:].strip().strip("\"'"))
    return data


BL_START_RE = re.compile(r"^" + re.escape(BL_START) + r"[ \t]*$", re.M)
BL_END_RE = re.compile(r"^" + re.escape(BL_END) + r"[ \t]*$", re.M)


def find_block(text):
    """(start, end) of the generated Backlinks block: markers must sit on their own lines;
    the LAST start marker wins, so prose that merely mentions the markers is never touched."""
    starts = list(BL_START_RE.finditer(text))
    if not starts:
        return None
    i = starts[-1].start()
    m = BL_END_RE.search(text, i)
    return i, (m.end() if m else len(text))


CAND_START, CAND_END = "<!-- candidates:start -->", "<!-- candidates:end -->"
CAND_RE = re.compile(r"^" + re.escape(CAND_START) + r"[ \t]*$.*?^" + re.escape(CAND_END) + r"[ \t]*$", re.M | re.S)


INST_START, INST_END = "<!-- instances:start -->", "<!-- instances:end -->"
INST_RE = re.compile(r"^" + re.escape(INST_START) + r"[ \t]*$.*?^" + re.escape(INST_END) + r"[ \t]*$\n?", re.M | re.S)


def strip_generated(body):
    """Drop generated regions (Backlinks, bridge candidates, pattern instances, highlights) so they never feed the graph."""
    b = find_block(body)
    body = body[:b[0]] if b else body
    return HL_RE.sub("", INST_RE.sub("", CAND_RE.sub("", body)))


def extract_links(text):
    text = FENCE_RE.sub("", text)
    text = INLINE_CODE_RE.sub("", text)
    out = []
    for m in LINK_RE.finditer(text):
        target = m.group(1).split("|")[0].split("#")[0].strip().rstrip("\\").strip()
        if target:
            out.append(target)
    return out


class Page:
    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)[:-3]
        text = read(path)
        fm, body = split_frontmatter(text)
        self.fm = parse_frontmatter(fm)
        self.body = body
        content = fm + "\n" + strip_generated(body)
        self.links = extract_links(content)

    @property
    def type(self):
        return self.fm.get("type", "") if isinstance(self.fm.get("type"), str) else ""

    @property
    def subject(self):
        s = self.fm.get("subject")
        if isinstance(s, str) and s:
            return s
        top = rel(self.path).split(os.sep)[0]
        return top if top != os.path.basename(self.path) else "_root"

    def gist(self):
        g = self.fm.get("gist")
        if isinstance(g, str) and g:
            return g
        for line in strip_generated(self.body).splitlines():
            s = line.strip()
            if not s or s.startswith(("#", ">", "---", "|", "!", "<!--", "```", "==⚠")):
                continue
            s = re.sub(r"[*_`]|==", "", s).lstrip("-• ").strip()
            s = LINK_RE.sub(lambda m: m.group(1).split("|")[-1], s)
            if len(s) > 20:
                return (s[:117] + "...") if len(s) > 120 else s
        return ""


def walk_vault():
    for d, dirs, files in os.walk(VAULT):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for f in files:
            if not f.startswith("."):
                yield os.path.join(d, f)


def name_keys(path):
    """Keys Obsidian matches a link against: basename without .md (and with it), lower-cased."""
    base = os.path.basename(path)
    keys = {base.lower()}
    if base.endswith(".md"):
        keys.add(base[:-3].lower())
    return keys


def load():
    pages = []
    all_names = defaultdict(list)  # lower-cased name -> paths, across the WHOLE vault
    for p in walk_vault():
        for k in name_keys(p):
            all_names[k].append(p)
    for p in walk_files():
        if p.endswith(".md") and not p.endswith(".excalidraw.md"):
            pages.append(Page(p))
    aliases = {}
    for pg in pages:
        al = pg.fm.get("aliases")
        for a in (al if isinstance(al, list) else [al] if al else []):
            aliases.setdefault(a.lower(), pg.path)
    return pages, all_names, aliases


def resolve(target, all_names, aliases, ambiguous=None):
    """Resolve like Obsidian: case-insensitive; [[a/b/note]] matches by path suffix;
    a bare name matching several vault files is ambiguous (prefer the one inside the brain root)."""
    t = target.strip().lower()
    if "/" in t:
        tt = t if os.path.splitext(t)[1] else t + ".md"
        for p in all_names.get(os.path.basename(tt), []):
            if os.path.relpath(p, VAULT).lower().endswith(tt):
                return p
        return None
    cands = all_names.get(t, [])
    if not cands:
        # Obsidian does NOT follow [[alias]] to a file: the caller reports these as broken.
        return None
    if len(cands) > 1 and ambiguous is not None:
        ambiguous.append((target, cands))
    inside = [p for p in cands if p.startswith(ROOT + os.sep)]
    return (inside or cands)[0]


def scanned(pg):
    return not is_skipped(pg.path)


# ---------------------------------------------------------------- commands
def graph():
    pages, names, aliases = load()
    by_path = {pg.path: pg for pg in pages}
    inbound, broken = defaultdict(set), []
    graph.ambiguous = []
    for pg in pages:
        if not scanned(pg):
            continue
        for t in pg.links:
            amb = []
            r = resolve(t, names, aliases, amb)
            for a in amb:
                graph.ambiguous.append((rel(pg.path), a[0], a[1]))
            if r is None:
                via = aliases.get(os.path.basename(t).lower())
                broken.append((rel(pg.path), t, f" (alias only -> {rel(via)})" if via else ""))
                if via and via != pg.path:
                    inbound[via].add(pg.path)
            elif r != pg.path:
                inbound[r].add(pg.path)
    return pages, names, aliases, by_path, inbound, broken


def cmd_links():
    _, _, _, _, _, broken = graph()
    for src, t, note in sorted(set(broken)):
        print(f"{src}\t[[{t}]]{note}")
    print(f"# {len(set(broken))} broken links", file=sys.stderr)


def writable(pg):
    if is_protected(pg.path) or is_skipped(pg.path):
        return False
    if rel(pg.path).startswith("_brain" + os.sep) and os.path.basename(pg.path) in NO_BACKLINK_FILES:
        return False
    return pg.type in BRAIN_TYPES


def wikilink(path, names):
    """[[name]], or a vault-path link when the bare name is ambiguous vault-wide."""
    name = os.path.basename(path)[:-3]
    md = {p for p in names.get(name.lower(), []) if p.endswith(".md")}
    if len(md) > 1:
        return f"[[{os.path.relpath(path, VAULT)[:-3]}|{name}]]"
    return f"[[{name}]]"


def render_backlinks(pg, inbound, by_path, names):
    srcs = sorted(inbound.get(pg.path, ()), key=lambda p: os.path.basename(p).lower())
    lines = [BL_START, "## Backlinks", "",
             "_Auto-generated by `_brain/tools/brain.py reindex`. Do not edit by hand._", ""]
    if srcs:
        for s in srcs:
            src = by_path.get(s)
            sub = src.subject if src else ""
            lines.append(f"- {wikilink(s, names)}" + (f" ({sub})" if sub else ""))
    else:
        lines.append("- _(nothing links here yet)_")
    lines.append(BL_END)
    return "\n".join(lines) + "\n"


def cmd_reindex():
    # Index first: it links every page, so backlinks computed afterwards are final in one pass.
    pages, names, _ = load()
    write_index(pages, names)
    write_instances()
    pages, names, aliases, by_path, inbound, broken = graph()
    changed = 0
    for pg in pages:
        if not writable(pg):
            continue
        text = read(pg.path)
        block = render_backlinks(pg, inbound, by_path, names)
        b = find_block(text)
        if b:
            i, j = b
            new = text[:i] + block.rstrip("\n") + text[j:]
            if not new.endswith("\n"):
                new += "\n"
        else:
            new = text.rstrip("\n") + "\n\n" + block
        if new != text:
            write_file(pg.path, new)
            changed += 1
    write_index(pages, names)
    cmd_suggest(write=True)
    if not DRY_RUN:
        _append_jsonl("snapshots.jsonl", snapshot_record())
    print(f"reindex: backlinks updated on {changed} page(s); index rebuilt; "
          f"{len(set(broken))} broken link(s) remain")


TYPE_ORDER = ["hub", "project", "concept", "entity", "source", "episode", "synthesis", "note", "moc"]


def write_index(pages, names):
    groups = defaultdict(lambda: defaultdict(list))
    for pg in pages:
        if is_skipped(pg.path):
            continue
        if rel(pg.path).startswith("_brain" + os.sep):
            if pg.type == "pattern":
                groups["patterns (domain-free)"]["pattern"].append(pg)
            continue
        t = pg.type or (CFG["frozen_label"] if is_protected(pg.path) else "untyped")
        groups[pg.subject][t].append(pg)
    out = [IX_START, ""]
    out.append(f"_Generated {datetime.date.today().isoformat()} by `brain.py reindex` "
               f"from page frontmatter. Edit the pages, not this list._")
    for subj in sorted(groups, key=lambda s: (s.startswith("patterns"), s == "_root", s.lower())):
        out += ["", f"## {subj}"]
        types = groups[subj]
        for t in sorted(types, key=lambda x: (TYPE_ORDER.index(x) if x in TYPE_ORDER else 99, x)):
            out += ["", f"### {t}"]
            for pg in sorted(types[t], key=lambda p: p.name.lower()):
                st = pg.fm.get("status")
                st = f" `{st}`" if isinstance(st, str) and st else ""
                g = pg.gist()
                out.append(f"- {wikilink(pg.path, names)}{st}" + (f" — {g}" if g else ""))
    out += ["", IX_END]
    block = "\n".join(out)
    text = read(INDEX) if os.path.exists(INDEX) else "# Index\n\n"
    i, j = text.find(IX_START), text.find(IX_END)
    if i != -1 and j != -1:
        text = text[:i] + block + text[j + len(IX_END):]
    else:
        text = text.rstrip("\n") + "\n\n" + block + "\n"
    if not os.path.exists(INDEX) or read(INDEX) != text:
        write_file(INDEX, text)


def cmd_lint():
    pages, names, aliases, by_path, inbound, broken = graph()
    today = datetime.date.today()
    orphans, stale, seeds, untyped, noauthor = [], [], [], [], []
    for pg in pages:
        if is_skipped(pg.path) or rel(pg.path).startswith("_brain" + os.sep) or is_protected(pg.path):
            continue
        if pg.type != "hub" and not inbound.get(pg.path):
            orphans.append(rel(pg.path))
        if not pg.type:
            untyped.append(rel(pg.path))
        elif pg.fm.get("author") not in (OWNER, "assistant"):
            noauthor.append(rel(pg.path))
        if pg.fm.get("status") == "seed":
            seeds.append(rel(pg.path))
        lr = pg.fm.get("last_reviewed")
        if isinstance(lr, str):
            try:
                d = datetime.date.fromisoformat(lr[:10])
                if (today - d).days > STALE_DAYS:
                    stale.append(f"{rel(pg.path)} (last_reviewed {lr})")
            except ValueError:
                stale.append(f"{rel(pg.path)} (bad date {lr!r})")
    dups = {}
    for n, ps in names.items():
        md = sorted({p for p in ps if p.endswith(".md")})
        if not n.endswith(".md") and len(md) > 1 and any(p.startswith(ROOT + os.sep) for p in md):
            dups[n] = md
    ambiguous = sorted({f"{s} -> [[{t}]] matches " + ", ".join(os.path.relpath(p, VAULT) for p in c)
                        for s, t, c in graph.ambiguous})

    corr = []
    for pg in pages:
        if os.path.basename(pg.path) == "corrections log.md":
            body = FENCE_RE.sub("", strip_generated(pg.body))
            for m in re.finditer(r"^### (C-\d+.*?)$(.*?)(?=^### |\Z)", body, re.M | re.S):
                title, entry = m.group(1).strip(), m.group(2)
                for field in ("Rule", "Scope"):
                    f = re.search(r"\*\*" + field + r":\*\*[ \t]*(\S.*)", entry)
                    if not f:
                        corr.append(f"{title}: missing {field}")

    def section(title, items):
        print(f"\n## {title} ({len(items)})")
        for it in items:
            print(f"- {it}")

    print(f"# brain lint — {today.isoformat()} — {len(pages)} markdown pages")
    section("Broken links", sorted({f"{s} -> [[{t}]]{n}" for s, t, n in broken}))
    section("Orphans (no inbound links)", sorted(orphans))
    section("Duplicate names vault-wide (case-insensitive; make bare [[links]] ambiguous)",
            [f"{n}: " + ", ".join(os.path.relpath(p, VAULT) for p in ps) for n, ps in sorted(dups.items())])
    section("Ambiguous links (use a path link like [[<folder>/<name>|<name>]])", ambiguous)
    section(f"Stale (last_reviewed > {STALE_DAYS} days)", sorted(stale))
    section("Seed pages (need growing)", sorted(seeds))
    section("Corrections log entries missing Rule or Scope", corr)
    section(f"Pages missing `author: {OWNER}|assistant`", sorted(noauthor))
    section("Untyped pages (no `type:` frontmatter)", sorted(untyped))
    section("Possible near-duplicates (similar name and text, not linked: merge, alias, part-of or analogous-to?)",
            [f"{a.name} ({a.subject}) ~ {b.name} ({b.subject}) — score {sc:.2f} (name {ns:.2f}, text {lx:.2f})"
             for a, b, sc, ns, lx in near_duplicates()])
    inst = instances_by_pattern()
    section("Patterns with fewer than 2 instances (a pattern needs evidence from 2+ places)",
            sorted(f"{rel(pg.path)} ({len(inst.get(pg.path, []))})" for pg in pages
                   if scanned(pg) and pg.type == "pattern" and len(inst.get(pg.path, [])) < 2))
    bad_an = []
    for pg in pages:
        if scanned(pg) and fm_link_targets(pg, "analogous-to"):
            body = strip_generated(pg.body).lower()
            if "alike:" not in body or "differs:" not in body:
                bad_an.append(rel(pg.path))
    section("analogous-to without 'alike:' and 'differs:' lines in the body", sorted(bad_an))


# ---------------------------------------------------------------- suggest (interpolation)
GENERIC_TYPES = ("hub", "schema", "self", "index", "log")
GLOBAL_SUBJECTS = ("global", "_root", "_brain")


# ---------------------------------------------------------------- similarity (stdlib TF-IDF + difflib)
STOPWORDS = set("""a an the and or of to in on for with by from as at is are was were be been being it its this
that these those into over under than then so not no via per vs we you i our your their can may might will
would should could also more most less such each other any all some one two how what when where which who
why using use used based new page see note notes""".split())
TOKEN_RE = re.compile(r"[a-z0-9]+")
CONTENT_TYPES = ("concept", "entity", "source", "synthesis", "project", "pattern", "episode", "note", "moc")


def tokens(text):
    out = []
    for t in TOKEN_RE.findall(text.lower()):
        if t in STOPWORDS or len(t) < 2:
            continue
        if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        out.append(t)
    return out


def aliases_of(pg):
    al = pg.fm.get("aliases")
    return [a for a in (al if isinstance(al, list) else [al] if al else []) if isinstance(a, str)]


def summary_text(pg, chars=800):
    """Title + aliases + gist + first prose of the body: what a page is *about*."""
    body = LINK_RE.sub(lambda m: m.group(1).split("|")[-1], FENCE_RE.sub("", strip_generated(pg.body)))
    prose = " ".join(l.strip() for l in body.splitlines()
                     if l.strip() and not l.lstrip().startswith(("#", "|", "<!--", "---")))
    g = pg.fm.get("gist") if isinstance(pg.fm.get("gist"), str) else ""
    return " ".join([pg.name, pg.name, " ".join(aliases_of(pg)), g, prose[:chars]])


class Tfidf:
    def __init__(self, docs):
        import math
        self.n = len(docs)
        df = defaultdict(int)
        for toks in docs.values():
            for t in set(toks):
                df[t] += 1
        self.idf = {t: math.log((1 + self.n) / (1 + d)) + 1 for t, d in df.items()}
        self.vecs = {k: self.vec(v) for k, v in docs.items()}

    def vec(self, toks):
        import math
        tf = defaultdict(float)
        for t in toks:
            tf[t] += 1
        v = {t: c * self.idf.get(t, math.log(1 + self.n) + 1) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    @staticmethod
    def cos(a, b):
        if len(a) > len(b):
            a, b = b, a
        return sum(x * b.get(t, 0.0) for t, x in a.items())


def name_sim(q, pg):
    """Best difflib ratio against the page name and aliases, rescaled so unrelated short names
    (raw ratio ~0.3-0.5 by chance) score 0 and only real resemblance (typos, plurals) counts."""
    import difflib
    q = q.lower().strip()
    raw = max(difflib.SequenceMatcher(None, q, n.lower()).ratio() for n in [pg.name] + aliases_of(pg))
    return max(0.0, (raw - 0.5) / 0.5)


def fm_link_targets(pg, key):
    v = pg.fm.get(key)
    out = []
    for x in (v if isinstance(v, list) else [v] if isinstance(v, str) and v else []):
        m = LINK_RE.search(x)
        t = (m.group(1) if m else x).split("|")[0].split("#")[0].strip()
        if t:
            out.append(t)
    return out


def instances_by_pattern(pages=None, names=None, aliases=None):
    """pattern path -> [instance pages] from every page's `instance-of:`."""
    if pages is None:
        pages, names, aliases = load()
    out = defaultdict(list)
    for pg in pages:
        if not scanned(pg):
            continue
        for t in fm_link_targets(pg, "instance-of"):
            r = resolve(t, names, aliases)
            if r:
                out[r].append(pg)
    return out


def similarity_space(pages):
    elig = [pg for pg in pages if scanned(pg) and pg.type in CONTENT_TYPES and not is_protected(pg.path)
            and (pg.type == "pattern" or not rel(pg.path).startswith("_brain" + os.sep))]
    return elig, Tfidf({pg.path: tokens(summary_text(pg)) for pg in elig})


def lookup_candidates(query, gist="", pattern=None, top=8):
    """Rank existing pages that might already cover `query`: before creating a page, look here."""
    pages, names, aliases = load()
    elig, tf = similarity_space(pages)
    qv = tf.vec(tokens(f"{query} {query} {gist}"))
    pat = resolve(pattern, names, aliases) if pattern else None
    inst = instances_by_pattern(pages, names, aliases) if pat else {}
    out = []
    for pg in elig:
        ns, lx = name_sim(query, pg), Tfidf.cos(qv, tf.vecs[pg.path])
        pb = 1.0 if pat and pg in inst.get(pat, []) else 0.0
        sc = 0.5 * ns + 0.5 * lx + 0.2 * pb
        out.append((sc, ns, lx, pb, pg))
    out.sort(key=lambda x: (-x[0], x[4].name.lower()))
    return out[:top]


def cmd_candidates(query, gist="", pattern=None, top=8):
    rows = lookup_candidates(query, gist, pattern, top)
    print(f"# candidates for {query!r} — decide: same (grow it / alias) · narrower (part-of) · "
          f"analogous (analogous-to) · new page")
    for sc, ns, lx, pb, pg in rows:
        print(f"{sc:5.2f}  name {ns:.2f}  text {lx:.2f}" + (f"  pattern {pb:.0f}" if pattern else "")
              + f"  {pg.name} ({pg.type}, {pg.subject})")
    log_usage("candidates", agent="brain.py", tool_run=True, summary=query,
              notes="top: " + "; ".join(f"{pg.name} {sc:.2f}" for sc, _, _, _, pg in rows[:5]))


def linked(a, b, nbr):
    return b.path in nbr.get(a.path, ()) or a.path in nbr.get(b.path, ())


def neighbours(pages, names, aliases, by_path):
    nbr = defaultdict(set)
    for pg in pages:
        if not scanned(pg):
            continue
        for t in pg.links:
            r = resolve(t, names, aliases)
            if r and r != pg.path and r in by_path:
                nbr[pg.path].add(r)
                nbr[r].add(pg.path)
    return nbr


def near_duplicates(threshold=0.5):
    pages, names, aliases, by_path, inbound, broken = graph()
    nbr = neighbours(pages, names, aliases, by_path)
    elig, tf = similarity_space(pages)
    elig = [pg for pg in elig if pg.type != "project"]
    out = []
    for i, a in enumerate(elig):
        for b in elig[i + 1:]:
            if linked(a, b, nbr):
                continue
            ns, lx = name_sim(a.name, b), Tfidf.cos(tf.vecs[a.path], tf.vecs[b.path])
            sc = 0.5 * ns + 0.5 * lx
            if sc >= threshold and (ns >= 0.5 or lx >= 0.5):
                out.append((a, b, sc, ns, lx))
    return sorted(out, key=lambda x: -x[2])


def render_instances(pattern_pg, inst, names):
    lines = [INST_START, "## Instances", "",
             "_Generated by `brain.py reindex` from `instance-of:` on other pages. Do not edit by hand._", ""]
    by_subj = defaultdict(list)
    for pg in inst:
        by_subj[pg.subject].append(pg)
    if not inst:
        lines.append("- _(no instances yet)_")
    for subj in sorted(by_subj):
        for pg in sorted(by_subj[subj], key=lambda p: p.name.lower()):
            g = pg.gist()
            lines.append(f"- **{subj}**: {wikilink(pg.path, names)}" + (f" — {g}" if g else ""))
    lines.append(INST_END)
    return "\n".join(lines) + "\n"


def write_instances():
    pages, names, aliases = load()
    inst = instances_by_pattern(pages, names, aliases)
    for pg in pages:
        if pg.type != "pattern" or not writable(pg):
            continue
        text = read(pg.path)
        block = render_instances(pg, inst.get(pg.path, []), names)
        m = INST_RE.search(text)
        if m:
            new = text[:m.start()] + block + text[m.end():]
        else:
            b = find_block(text)
            head, tail = (text[:b[0]], text[b[0]:]) if b else (text, "")
            new = head.rstrip("\n") + "\n\n" + block + ("\n" + tail if tail else "")
        if new != text:
            write_file(pg.path, new)


# ---------------------------------------------------------------- suggest (interpolation)
GENERIC_TYPES = ("hub", "schema", "self", "index", "log", "pattern")
GLOBAL_SUBJECTS = ("global", "_root", "_brain")


def bridge_candidates(top=15, keep_rejected=False):
    """Unlinked cross-subject pairs, scored by three signals (shown separately):
    structure = Adamic-Adar over shared neighbours (+1 per unlinked mention of the other's name),
    text      = 2 x TF-IDF cosine of what the pages are about (similar, not identical, wording),
    pattern   = 1 per shared domain-free pattern (`instance-of:`).
    Pairs the owner's PDF highlights point at get a small boost (0.25 x log(1 + highlights))."""
    import math
    pages, names, aliases, by_path, inbound, broken = graph()
    nbr = neighbours(pages, names, aliases, by_path)
    elig = [pg for pg in pages
            if scanned(pg) and pg.type not in GENERIC_TYPES and pg.subject not in GLOBAL_SUBJECTS]
    hubs = {pg.path for pg in pages if pg.type in GENERIC_TYPES or pg.subject in GLOBAL_SUBJECTS}
    _, tf = similarity_space(elig)
    pats = defaultdict(set)
    for pat, inst in instances_by_pattern(pages, names, aliases).items():
        for pg in inst:
            pats[pg.path].add(pat)
    bodies = {pg.path: FENCE_RE.sub("", strip_generated(pg.body)) for pg in elig}
    interest = interest_map(pages)
    rejected = set() if keep_rejected else rejected_pairs()
    rows = []
    for i, a in enumerate(elig):
        for b in elig[i + 1:]:
            if a.subject == b.subject or linked(a, b, nbr):
                continue
            if rejected and frozenset((a.name.lower(), b.name.lower())) in rejected:
                continue
            shared = (nbr[a.path] & nbr[b.path]) - hubs
            st = sum(1 / math.log(len(nbr[x]) + 1.5) for x in shared) if len(shared) >= 2 else 0.0
            why = []
            if st:
                why.append("shared: " + ", ".join(sorted(by_path[x].name for x in shared)[:4]))
            for x, y in ((a, b), (b, a)):
                if len(y.name) >= 4 and re.search(r"(?<![\w-])" + re.escape(y.name) + r"(?![\w-])", bodies[x.path], re.I):
                    st += 1.0
                    why.append(f"'{y.name}' mentioned in {x.name} without a link")
            lx = Tfidf.cos(tf.vecs.get(a.path, {}), tf.vecs.get(b.path, {}))
            lx = 2 * lx if lx >= 0.12 else 0.0
            sp = pats[a.path] & pats[b.path]
            pt = float(len(sp))
            if sp:
                why.append("same pattern: " + ", ".join(sorted(os.path.basename(x)[:-3] for x in sp)))
            total = st + lx + pt
            if total >= 0.5:
                hi = interest.get(a.path, 0) + interest.get(b.path, 0)
                if hi:  # the owner's highlights point here: rank higher, never create a candidate alone
                    total += 0.25 * math.log1p(hi)
                    why.append(f"highlighted {hi}x")
                rows.append((a, b, total, st, lx, pt, "; ".join(why)))
    rows.sort(key=lambda r: (-r[2], r[0].name.lower(), r[1].name.lower()))
    return rows[:top]


def render_candidates(cands, names):
    lines = [CAND_START, "",
             f"_Generated {datetime.date.today().isoformat()} by `brain.py suggest`. Unreviewed: "
             "confirm a candidate by adding a real link or a bridge line above; ignore the rest._", ""]
    if not cands:
        lines.append("- _(no candidates right now)_")
    for a, b, sc, st, lx, pt, why in cands:
        lines.append(f"- {wikilink(a.path, names)} ({a.subject}) ↔ {wikilink(b.path, names)} ({b.subject}) "
                     f"— score {sc:.2f} (structure {st:.2f} · text {lx:.2f} · pattern {pt:.0f})"
                     + (f" — {why}" if why else ""))
    lines += ["", CAND_END]
    return "\n".join(lines)


def cmd_suggest(write=False, top=15):
    cands = bridge_candidates(top)
    _, names, *_ = load()
    if not write:
        for a, b, sc, st, lx, pt, why in cands:
            print(f"{sc:5.2f} [structure {st:.2f} · text {lx:.2f} · pattern {pt:.0f}]  "
                  f"{a.name} ({a.subject})  <->  {b.name} ({b.subject})" + (f"  | {why}" if why else ""))
        return
    path = os.path.join(BRAIN, "bridges.md")
    text = read(path)
    block = render_candidates(cands, names)
    m = re.search(r"^" + re.escape(CAND_START) + r".*?^" + re.escape(CAND_END) + r"[ \t]*$", text, re.M | re.S)
    if m:
        new = text[:m.start()] + block + text[m.end():]
    else:
        b = find_block(text)
        head, tail = (text[:b[0]], text[b[0]:]) if b else (text, "")
        new = head.rstrip("\n") + "\n\n## Candidates (unreviewed)\n\n" + block + "\n\n" + tail
    if new != text:
        write_file(path, new)
    print(f"suggest: {len(cands)} candidate(s) written to bridges.md")


# ---------------------------------------------------------------- PDF highlights (stdlib; Ghostscript optional)
# A researcher's highlights are their interest signal. Read them straight from the PDF (standard
# annotation objects, as written by Obsidian PDF++, PyMuPDF, Preview, Acrobat, Zotero, ...), map each
# colour to a role, and optionally append a generated "## Highlights" block to the paper's source note.
HL_START, HL_END = "<!-- highlights:start -->", "<!-- highlights:end -->"
HL_RE = re.compile(r"^" + re.escape(HL_START) + r"[ \t]*$.*?^" + re.escape(HL_END) + r"[ \t]*$\n?", re.M | re.S)
MARKUP = ("Highlight", "Underline", "Squiggly", "StrikeOut")
DEFAULT_HL_COLORS = []  # no meanings until the owner defines them, e.g.
# [{"name": "green", "hex": "#7cc868", "role": "finding"}, {"name": "yellow", "hex": "#facd5a", "role": "background"}]
DEFAULT_ROLE = "important"  # highlighted = probably important; colours mean nothing unless the owner says so
PDF_WS, PDF_DELIM = b" \t\r\n\x00\x0c", b"()<>[]{}/%"


class PdfRef(tuple):
    pass


class PdfName(str):
    pass


def _pdf_skip(d, i):
    n = len(d)
    while i < n:
        c = d[i:i + 1]
        if c in (b" ", b"\t", b"\r", b"\n", b"\x00", b"\x0c"):
            i += 1
        elif c == b"%":
            while i < n and d[i:i + 1] not in (b"\r", b"\n"):
                i += 1
        else:
            break
    return i


def _pdf_token_end(d, i):
    n = len(d)
    while i < n and d[i:i + 1] not in (b" ", b"\t", b"\r", b"\n", b"\x00", b"\x0c") and d[i] not in PDF_DELIM:
        i += 1
    return i


NUM_RE = re.compile(rb"[+-]?(\d+\.?\d*|\.\d+)")
REF_RE = re.compile(rb"\s+(\d+)\s+R(?![^\s()<>\[\]{}/%])")


def _pdf_parse(d, i):
    """Parse one PDF object at d[i:]; return (value, next index). Small, forgiving, stdlib only."""
    i = _pdf_skip(d, i)
    c = d[i:i + 1]
    if d.startswith(b"<<", i):
        out, i = {}, i + 2
        while True:
            i = _pdf_skip(d, i)
            if d.startswith(b">>", i):
                return out, i + 2
            k, i = _pdf_parse(d, i)
            v, i = _pdf_parse(d, i)
            out[str(k)] = v
    if c == b"[":
        out, i = [], i + 1
        while True:
            i = _pdf_skip(d, i)
            if d[i:i + 1] == b"]":
                return out, i + 1
            v, i = _pdf_parse(d, i)
            out.append(v)
    if c == b"(":
        buf, depth, i = bytearray(), 1, i + 1
        esc = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}
        while i < len(d):
            ch = d[i:i + 1]
            if ch == b"\\":
                nx = d[i + 1:i + 2]
                if nx in esc:
                    buf += esc[nx]; i += 2
                elif nx in (b"\r", b"\n"):
                    i += 2 + (nx == b"\r" and d[i + 2:i + 3] == b"\n")
                elif nx.isdigit():
                    m = re.match(rb"[0-7]{1,3}", d[i + 1:i + 4])
                    buf.append(int(m.group(0), 8) & 255); i += 1 + len(m.group(0))
                else:
                    buf += nx; i += 2
                continue
            if ch == b"(":
                depth += 1
            elif ch == b")":
                depth -= 1
                if not depth:
                    return bytes(buf), i + 1
            buf += ch
            i += 1
        return bytes(buf), i
    if c == b"<":
        j = d.index(b">", i)
        hx = re.sub(rb"\s", b"", d[i + 1:j])
        return bytes.fromhex((hx + b"0" * (len(hx) % 2)).decode()), j + 1
    if c == b"/":
        j = _pdf_token_end(d, i + 1)
        name = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), d[i + 1:j])
        return PdfName(name.decode("latin-1")), j
    m = NUM_RE.match(d, i)
    if m:
        r = REF_RE.match(d, m.end())
        if r and b"." not in m.group(0):
            return PdfRef((int(m.group(0)), int(r.group(1)))), r.end()
        s = m.group(0)
        return (float(s) if b"." in s else int(s)), m.end()
    j = _pdf_token_end(d, i)
    word = d[i:j].decode("latin-1")
    if j == i:  # stray delimiter; step over it
        return None, i + 1
    return {"true": True, "false": False, "null": None}.get(word, PdfName("@" + word)), j


OBJ_RE = re.compile(rb"(?<![0-9])(\d+)\s+(\d+)\s+obj\b")


def _pdf_stream(d, obj, i):
    """If a stream follows the object dictionary at i, return its raw bytes and the index after it."""
    i = _pdf_skip(d, i)
    if not d.startswith(b"stream", i):
        return None, i
    i += 6
    i += 2 if d.startswith(b"\r\n", i) else 1
    n = obj.get("Length") if isinstance(obj, dict) else None
    if isinstance(n, int) and d.startswith(b"endstream", _pdf_skip(d, i + n)):
        return d[i:i + n], i + n
    j = d.find(b"endstream", i)
    j = len(d) if j < 0 else j
    return d[i:j].rstrip(b"\r\n"), j


def _pdf_decode(obj, raw):
    f = obj.get("Filter")
    f = f if isinstance(f, list) else [f] if f else []
    for name in f:
        if name in ("FlateDecode", "Fl"):
            raw = zlib.decompress(raw)
        else:
            raise ValueError(f"unsupported stream filter {name}")
    return raw


class Pdf:
    """Just enough of a PDF reader for annotations: objects (incl. object streams), pages, annots."""

    def __init__(self, path):
        with open(path, "rb") as fh:
            d = fh.read()
        self.encrypted = b"/Encrypt" in d
        self.objs, i = {}, 0
        while True:
            m = OBJ_RE.search(d, i)
            if not m:
                break
            try:
                obj, j = _pdf_parse(d, m.end())
                raw, j = _pdf_stream(d, obj, j)
            except Exception:
                i = m.end()
                continue
            self.objs[int(m.group(1))] = obj
            if raw is not None and isinstance(obj, dict) and obj.get("Type") == "ObjStm":
                try:
                    self._objstm(obj, _pdf_decode(obj, raw))
                except Exception:
                    pass
            i = max(j, m.end())

    def _objstm(self, obj, data):
        first, n = obj.get("First", 0), obj.get("N", 0)
        head = [int(x) for x in data[:first].split()]
        for k in range(min(n, len(head) // 2)):
            num, off = head[2 * k], head[2 * k + 1]
            try:
                self.objs[num], _ = _pdf_parse(data, first + off)
            except Exception:
                pass

    def get(self, v, depth=0):
        while isinstance(v, PdfRef) and depth < 32:
            v, depth = self.objs.get(v[0]), depth + 1
        return v

    def pages(self):
        cats = [o for o in self.objs.values() if isinstance(o, dict) and o.get("Type") == "Catalog"]
        out, seen = [], set()

        def walk(node):
            node_obj = self.get(node)
            key = node[0] if isinstance(node, PdfRef) else id(node_obj)
            if not isinstance(node_obj, dict) or key in seen:
                return
            seen.add(key)
            kids = self.get(node_obj.get("Kids"))
            if kids is not None and node_obj.get("Type") != "Page":
                for k in kids:
                    walk(k)
            else:
                out.append(node_obj)
        if cats:
            walk(cats[-1].get("Pages"))
        return out


def pdf_text(v):
    if isinstance(v, bytes):
        if v.startswith(b"\xfe\xff"):
            return v[2:].decode("utf-16-be", "replace")
        if v.startswith(b"\xef\xbb\xbf"):
            return v[3:].decode("utf-8", "replace")
        return v.decode("latin-1")
    return "" if v is None else str(v)


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[k:k + 2], 16) / 255 for k in (0, 2, 4))


def rgb_hex(c):
    return "#" + "".join(f"{max(0, min(255, round(x * 255))):02x}" for x in c)


def colour_family(rgb):
    """Plain colour name for asking the owner ("green", "pink", ...)."""
    if not rgb:
        return "none"
    import colorsys
    h, l, sat = colorsys.rgb_to_hls(*rgb)
    if sat < 0.15 or l < 0.1 or l > 0.95:
        return "grey"
    deg = h * 360
    for limit, name in ((15, "red"), (40, "orange"), (70, "yellow"), (165, "green"), (195, "cyan"),
                        (255, "blue"), (290, "purple"), (350, "pink"), (360, "red")):
        if deg < limit:
            return name
    return "red"


def classify_color(rgb):
    """→ (colour name, role). The role is the owner's own meaning for that colour, if they set one in
    config.json → highlight_colors; otherwise every highlight is simply 'important'. Never guessed."""
    fam = colour_family(rgb)
    if not rgb or not HL_COLORS:
        return fam, DEFAULT_ROLE
    best = min(HL_COLORS, key=lambda e: sum((a - b) ** 2 for a, b in zip(rgb, hex_rgb(e["hex"]))))
    dist = sum((a - b) ** 2 for a, b in zip(rgb, hex_rgb(best["hex"]))) ** 0.5
    return (best.get("name") or fam, best.get("role") or DEFAULT_ROLE) if dist <= 0.15 else (fam, DEFAULT_ROLE)


def colours_to_ask(hls):
    """Colours with no meaning set by the owner, when there are 2+ of them: [(colour, count, sample)]."""
    named = {e.get("name") for e in HL_COLORS}
    groups = defaultdict(list)
    for h in hls:
        if h["colour_name"] not in named:
            groups[h["colour_name"]].append(h)
    if len(groups) < 2:
        return []
    return [(c, len(g), next((x["text"] or x["comment"] for x in g if x["text"] or x["comment"]), ""))
            for c, g in sorted(groups.items(), key=lambda kv: -len(kv[1]))]


def _gs_text(path, pages):
    """Text under highlights via Ghostscript's txtwrite device (optional). {page: [(x0, y, x1, size, ch)]}."""
    gs = shutil.which("gs") or shutil.which("gswin64c")
    if not gs or not pages:
        return None
    out = {}
    for p in sorted(pages):
        try:
            xml = subprocess.run([gs, "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-sDEVICE=txtwrite",
                                  "-dTextFormat=0", f"-dFirstPage={p}", f"-dLastPage={p}", "-sOutputFile=-", path],
                                 capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
        except (OSError, subprocess.SubprocessError):
            return None
        chars = []
        for sm in re.finditer(r'<span bbox="[^"]*"[^>]*?size="([\d.]+)"[^>]*>(.*?)</span>', xml, re.S):
            size = float(sm.group(1))
            for cm in re.finditer(r'<char bbox="([-\d.]+) ([-\d.]+) ([-\d.]+) ([-\d.]+)" c="((?:[^"]|&quot;)*)"/>', sm.group(2)):
                x0, y0, x1, _ = (float(cm.group(k)) for k in range(1, 5))
                chars.append((x0, y0, x1, size, html.unescape(cm.group(5))))
        out[p] = chars
    return out


PDFKIT_SWIFT = r"""import Foundation
import PDFKit
// stdin: {"file": path, "items": [{"page": 1, "quads": [[x0,y0,...8 numbers], ...]}]}  stdout: ["text", ...]
let data = FileHandle.standardInput.readDataToEndOfFile()
let req = try! JSONSerialization.jsonObject(with: data) as! [String: Any]
let doc = PDFDocument(url: URL(fileURLWithPath: req["file"] as! String))
var out: [String] = []
for item in req["items"] as! [[String: Any]] {
    let p = item["page"] as! Int
    guard let d = doc, p >= 1, p <= d.pageCount, let page = d.page(at: p - 1) else { out.append(""); continue }
    var parts: [String] = []
    for q in item["quads"] as! [[Double]] {
        let xs = [q[0], q[2], q[4], q[6]], ys = [q[1], q[3], q[5], q[7]]
        let h = ys.max()! - ys.min()!
        let r = CGRect(x: xs.min()!, y: ys.min()! + h * 0.2, width: xs.max()! - xs.min()!, height: h * 0.6)
        if let s = page.selection(for: r)?.string { parts.append(s.trimmingCharacters(in: .whitespacesAndNewlines)) }
    }
    out.append(parts.joined(separator: "\n"))
}
FileHandle.standardOutput.write(try! JSONSerialization.data(withJSONObject: out))
"""


def _pdfkit_text(path, found):
    """macOS only, optional: PDFKit (what Preview uses) puts spaces between words reliably.
    Compiled once with swiftc into the temp folder; returns one string per highlight, or None."""
    swiftc = shutil.which("swiftc")
    if sys.platform != "darwin" or not swiftc or not found:
        return None
    tag = hashlib.sha1(PDFKIT_SWIFT.encode()).hexdigest()[:10]
    exe = os.path.join(tempfile.gettempdir(), f"leon-pdftext-{tag}")
    try:
        if not os.path.exists(exe):
            src = exe + ".swift"
            with open(src, "w", encoding="utf-8") as fh:
                fh.write(PDFKIT_SWIFT)
            subprocess.run([swiftc, "-O", "-o", exe, src], capture_output=True, timeout=300, check=True)
        req = {"file": os.path.abspath(path), "items": [{"page": h["page"], "quads": h["_quads"]} for h in found]}
        res = subprocess.run([exe], input=json.dumps(req).encode(), capture_output=True, timeout=300)
        out = json.loads(res.stdout or b"null")
        return out if isinstance(out, list) and len(out) == len(found) else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _merge_text(g, k):
    """Characters from Ghostscript (keeps ligatures such as 'fi'), word breaks from PDFKit;
    characters only PDFKit saw (e.g. a hyphen at a line break) are kept too."""
    G, lig = [], set()
    for ch in g or "":
        if ch.isspace():
            continue
        n = unicodedata.normalize("NFKC", ch)
        G += list(n)
        if len(n) > 1:
            lig.add(len(G))  # index right after an expanded ligature
    K, gaps = [], set()
    for ch in unicodedata.normalize("NFKC", k or ""):
        if ch.isspace():
            if K:
                gaps.add(len(K))
        else:
            K.append(ch)
    if not G:
        return _dehyphen(k or "")
    if not K:
        return _dehyphen(g)
    sm = difflib.SequenceMatcher(None, K, G, autojunk=False)
    if sm.ratio() < 0.6:
        return _dehyphen(k)
    out = []
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        if op == "equal":
            for t in range(a1 - a0):
                if t and (a0 + t) in gaps and (b0 + t) not in lig:
                    out.append(" ")
                out.append(G[b0 + t])
        else:
            glued = any(x in lig for x in range(b0 + 1, b1 + 1))  # a ligature PDFKit could not read
            if glued and out and out[-1] == " ":
                out.pop()
            if a0 in gaps and out and out[-1] != " " and b0 not in lig and not glued:
                out.append(" ")
            out += G[b0:b1] if b1 > b0 else K[a0:a1]
            if glued:
                continue
        if a1 in gaps and out and out[-1] != " " and b1 not in lig:
            out.append(" ")
    return _dehyphen("".join(out))


def _dehyphen(t):
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"(?<=[a-z])- (?=[a-z])", "", t)          # angioinva- sive -> angioinvasive
    return re.sub(r"(?<=[A-Z0-9])- (?=[a-z])", "-", t)   # VI- associated -> VI-associated


def _text_in_quads(chars, quads, height):
    lines = []
    for q in quads:
        xs, ys = q[0::2], q[1::2]
        qx0, qx1 = min(xs), max(xs)
        qy0, qy1 = height - max(ys), height - min(ys)  # txtwrite measures y from the top
        mid = (qy0 + qy1) / 2
        hits = sorted((c for c in chars if qx0 - 1 <= (c[0] + c[2]) / 2 <= qx1 + 1
                       and qy0 - 0.4 * c[3] <= c[1] - 0.3 * c[3] <= qy1 + 0.4 * c[3]
                       and abs(c[1] - 0.3 * c[3] - mid) <= max(qy1 - qy0, c[3])), key=lambda c: c[0])
        s, last = "", None
        for c in hits:
            if last is not None and c[0] - last[2] > 0.2 * c[3] and not s.endswith(" "):
                s += " "
            s += c[4]
            last = c
        if s.strip():
            lines.append(s.strip())
    text = ""
    for ln in lines:
        text = text[:-1] + ln if text.endswith("-") else (text + " " + ln if text else ln)
    return re.sub(r"\s+", " ", text).strip()


def read_highlights(path, with_text=True):
    """[{page, kind, color, colour_name, role, text, comment, author}] in reading order, plus a note."""
    pdf = Pdf(path)
    found = []
    for n, page in enumerate(pdf.pages(), 1):
        annots = pdf.get(page.get("Annots")) or []
        box = pdf.get(page.get("MediaBox")) or [0, 0, 612, 792]
        height = float(pdf.get(box[3])) - float(pdf.get(box[1]))
        for ref in annots:
            a = pdf.get(ref)
            if not isinstance(a, dict) or a.get("Subtype") not in MARKUP:
                continue
            c = [float(pdf.get(x)) for x in (pdf.get(a.get("C")) or [])]
            rgb = tuple(c[:3]) if len(c) == 3 else ((1 - c[0],) * 3 if len(c) == 1 else None)
            qp = [float(pdf.get(x)) for x in (pdf.get(a.get("QuadPoints")) or [])]
            quads = [qp[k:k + 8] for k in range(0, len(qp) - 7, 8)]
            if not quads and a.get("Rect"):
                x0, y0, x1, y1 = (float(pdf.get(x)) for x in pdf.get(a["Rect"]))
                quads = [[x0, y1, x1, y1, x0, y0, x1, y0]]
            name, role = classify_color(rgb)
            top = max((q[1] for q in quads), default=0)
            left = min((q[0] for q in quads), default=0)
            found.append({"page": n, "kind": a.get("Subtype"), "color": rgb_hex(rgb) if rgb else None,
                          "colour_name": name, "role": role, "text": "",
                          "comment": pdf_text(pdf.get(a.get("Contents"))).strip(),
                          "author": pdf_text(pdf.get(a.get("T"))).strip(),
                          "_quads": quads, "_height": height, "_pos": (n, -round(top), left)})
    note = ""
    if pdf.encrypted:
        note = "PDF is encrypted: comments may be unreadable."
    if with_text and found:
        gs = _gs_text(path, {h["page"] for h in found})
        kit = _pdfkit_text(path, found)
        if gs is None and kit is None:
            note = (note + " " if note else "") + ("Highlighted text not extracted: install Ghostscript (`gs`) "
                                                   "to read it. Pages, colours and comments are complete.")
        for i, h in enumerate(found):
            g = _text_in_quads(gs.get(h["page"], []), h["_quads"], h["_height"]) if gs is not None else ""
            h["text"] = _merge_text(g, kit[i] if kit else "")
    found.sort(key=lambda h: h["_pos"])
    for h in found:
        for k in ("_quads", "_height", "_pos"):
            h.pop(k)
    return found, note


PDFPP_RE = re.compile(r"\[\[([^\]|#\n]+?\.pdf)#([^\]|\n]+)(?:\|([^\]\n]*))?\]\]")


def pdfpp_links(text):
    """Highlights quoted into notes as PDF++ links: [[file.pdf#page=3&selection=...&color=red|label]]."""
    out = []
    for m in PDFPP_RE.finditer(text):
        params = dict(p.split("=", 1) for p in m.group(2).split("&") if "=" in p)
        if "selection" not in params and "annotation" not in params and "color" not in params:
            continue
        col = params.get("color", "")
        role = next((e.get("role") for e in HL_COLORS if e.get("name", "").lower() == col.lower()), None)
        if role is None and re.fullmatch(r"[0-9a-fA-F]{6}|#[0-9a-fA-F]{6}", col):
            role = classify_color(hex_rgb(col))[1]
        line = text[text.rfind("\n", 0, m.start()) + 1:text.find("\n", m.end()) % (len(text) + 1)]
        quote = re.sub(r"^[>\s]*", "", PDFPP_RE.sub("", line)).strip()
        out.append({"file": m.group(1), "page": int(params.get("page", 0) or 0), "color": col,
                    "role": role or DEFAULT_ROLE, "label": m.group(3) or "", "text": quote})
    return out


def skim_notes(path):
    """Notes from a Skim .skim sidecar (binary plist), best effort."""
    try:
        with open(path, "rb") as fh:
            pl = plistlib.load(fh)
    except Exception:
        return []
    if isinstance(pl, list):  # Skim's plain format: one dict per note
        out = []
        for o in pl:
            if not isinstance(o, dict) or "pageIndex" not in o:
                continue
            col = o.get("color")
            rgb = tuple(float(x) for x in col[:3]) if isinstance(col, list) and len(col) >= 3 else None
            name, role = classify_color(rgb)
            out.append({"page": int(o.get("pageIndex", 0)) + 1, "kind": str(o.get("type", "")),
                        "color": rgb_hex(rgb) if rgb else None, "colour_name": name, "role": role,
                        "text": str(o.get("contents") or "").strip(), "comment": "",
                        "author": str(o.get("userName") or "Skim")})
        return sorted(out, key=lambda h: h["page"])
    objs = pl.get("$objects", []) if isinstance(pl, dict) else []

    def deref(v):
        return objs[v.data] if isinstance(v, plistlib.UID) and v.data < len(objs) else v
    out = []
    for o in objs:
        if isinstance(o, dict) and "type" in o and "pageIndex" in o:
            kind = str(deref(o.get("type")))
            col = deref(o.get("color"))
            rgb = None
            if isinstance(col, dict) and isinstance(col.get("NSRGB"), bytes):
                parts = col["NSRGB"].rstrip(b"\x00").split()
                rgb = tuple(float(x) for x in parts[:3]) if len(parts) >= 3 else None
            name, role = classify_color(rgb)
            out.append({"page": int(deref(o.get("pageIndex")) or 0) + 1, "kind": kind,
                        "color": rgb_hex(rgb) if rgb else None, "colour_name": name, "role": role,
                        "text": str(deref(o.get("contents")) or "").strip(), "comment": "", "author": "Skim"})
    return sorted(out, key=lambda h: h["page"])


def source_note_for(pdf_path):
    """The source note that owns this PDF: '<folder>/<folder name>.md', else a note in the folder linking to it."""
    d = os.path.dirname(pdf_path)
    own = os.path.join(d, os.path.basename(d) + ".md")
    if os.path.exists(own):
        return own
    fn = os.path.basename(pdf_path)
    for f in sorted(os.listdir(d)):
        if f.endswith(".md") and fn in read(os.path.join(d, f)):
            return os.path.join(d, f)
    return None


def render_highlights(pdf_path, hls, note=""):
    fn = os.path.basename(pdf_path)
    lines = [HL_START, "## Highlights", "",
             f"_Generated {datetime.date.today().isoformat()} by `brain.py highlights` from [[{fn}]]: "
             f"{len(hls)} highlight(s). Re-running replaces only this block._"]
    if note:
        lines.append(f"_{note}_")
    for role in sorted({h["role"] for h in hls}, key=lambda r: (r != DEFAULT_ROLE, r)):
        group = [h for h in hls if h["role"] == role]
        lines += ["", f"### {role.capitalize()} ({len(group)})"]
        for h in group:
            quote = h["text"] or (f"({h['kind'].lower()}, text not extracted)" if h.get("kind") else "")
            why = f" — {h['comment']}" if h["comment"] and h["comment"] != h["text"] else ""
            col = f" ({h['colour_name']})" if role == DEFAULT_ROLE and h["colour_name"] not in ("none", "") else ""
            lines.append(f"- “{quote}” [[{fn}#page={h['page']}|p.{h['page']}]]{col}{why}")
    lines.append(HL_END)
    return "\n".join(lines) + "\n"


def write_highlights(note_path, block):
    """Replace this note's highlights block, or append one before Backlinks. Never touches other text."""
    text = read(note_path)
    if HL_RE.search(text):
        new = HL_RE.sub(lambda m: block, text, count=1)
    else:
        b = find_block(text)
        head, tail = (text[:b[0]], text[b[0]:]) if b else (text, "")
        new = head.rstrip("\n") + "\n\n" + block + ("\n" + tail if tail else "")
    if new != text:
        write_file(note_path, new)
        return True
    return False


def interest_map(pages):
    """How strongly the owner's highlights point at each page: a source counts its own highlights;
    any page counts highlight quotes that mention its name or an alias."""
    quotes, interest = [], defaultdict(int)
    for pg in pages:
        m = HL_RE.search(pg.body)
        if m:
            q = [ln for ln in m.group(0).splitlines() if ln.startswith("- “")]
            interest[pg.path] += len(q)
            quotes += [LINK_RE.sub("", ln).lower() for ln in q]  # the page link names the PDF, not the idea
    if not quotes:
        return interest
    for pg in pages:
        for nm in {pg.name, *aliases_of(pg)}:
            if len(nm) >= 4:
                rx = re.compile(r"(?<![\w-])" + re.escape(nm.lower()) + r"(?![\w-])")
                interest[pg.path] += sum(1 for q in quotes if rx.search(q))
    return interest


def cmd_highlights(target, as_json=False, write=False, top=15):
    if not target:
        pages, *_ = load()
        im = interest_map(pages)
        rows = sorted(((v, pg) for pg in pages for v in [im.get(pg.path, 0)] if v), key=lambda r: (-r[0], r[1].name))
        print(f"# interest: pages your highlights point at most ({len(rows)} with any)")
        for v, pg in rows[:top]:
            print(f"{v:4d}  {pg.name} ({pg.type or '?'}, {pg.subject or '?'})")
        return
    path = target if os.path.isabs(target) else os.path.join(os.getcwd(), target)
    if not os.path.exists(path):
        path = os.path.join(ROOT, target)
    files = []
    if os.path.isdir(path):
        for d, dirs, fs in os.walk(path):
            dirs[:] = [x for x in dirs if not x.startswith(".")]
            files += [os.path.join(d, f) for f in sorted(fs) if f.lower().endswith((".pdf", ".skim"))]
    else:
        files = [path]
    report, total = [], 0
    for f in sorted(files):
        if f.lower().endswith(".skim"):
            hls, note = skim_notes(f), "Skim sidecar"
        else:
            hls, note = read_highlights(f)
        total += len(hls)
        entry = {"file": rel(f), "count": len(hls), "by_role": dict(Counter(h["role"] for h in hls)),
                 "by_colour": dict(Counter(h["colour_name"] for h in hls)), "note": note, "highlights": hls}
        ask = colours_to_ask(hls)
        if ask:
            entry["ask_owner"] = [{"colour": c, "count": n, "sample": smp} for c, n, smp in ask]
        sn = source_note_for(f) if f.lower().endswith(".pdf") else None
        if sn:
            linked = pdfpp_links(read(sn))
            if linked:
                entry["pdfpp_links"] = linked
        if write and f.lower().endswith(".pdf") and hls:
            if sn and is_protected(sn):
                entry["written"] = "skipped: frozen"
            elif sn:
                entry["written"] = rel(sn) if write_highlights(sn, render_highlights(f, hls, note)) else "unchanged"
            else:
                entry["written"] = "skipped: no source note in the PDF's folder"
        report.append(entry)
    if as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return
    for e in report:
        roles = " · ".join(f"{k} {v}" for k, v in sorted(e["by_role"].items(), key=lambda kv: -kv[1]))
        print(f"\n## {e['file']} — {e['count']} highlight(s)" + (f": {roles}" if roles else ""))
        if e["note"]:
            print(f"_{e['note']}_")
        if e.get("ask_owner"):
            print("Colours found, no meanings set (all treated as important). Ask the owner what each colour "
                  "means, or nothing; save answers in config.json → highlight_colors:")
            for a in e["ask_owner"]:
                print(f"  - {a['colour']} ×{a['count']}: “{a['sample'][:80]}”")
        for h in e["highlights"][:top]:
            txt = h["text"] or "(no text)"
            print(f"- p.{h['page']} [{h['colour_name']}{'' if h['role'] == DEFAULT_ROLE else ' = ' + h['role']}] {txt[:140]}"
                  + (f"  — {h['comment'][:80]}" if h["comment"] and h["comment"] != h["text"] else ""))
        if e["count"] > top:
            print(f"- … {e['count'] - top} more (use --top or --json)")
        for k in e.get("pdfpp_links", [])[:top]:
            print(f"- note link p.{k['page']} [{k['role']}/{k['color']}] {k['text'][:120]}")
        if "written" in e:
            print(f"→ {e['written']}")
    print(f"\n# {total} highlight(s) in {len(report)} file(s)" + ("" if write else " — read-only; add --write to file them"))


SUBJECT_FOLDERS = ("projects", "concepts", "entities", "sources", "episodes", "syntheses")


def cmd_new_subject(name):
    """Scaffold a subject: typed folders + '<name> hub.md' from the hub template."""
    d = os.path.join(ROOT, name)
    hub = os.path.join(d, f"{name} hub.md")
    for f in SUBJECT_FOLDERS if not DRY_RUN else ():
        os.makedirs(os.path.join(d, f), exist_ok=True)
    if os.path.exists(hub):
        print(f"exists: {rel(hub)}")
        return
    today = datetime.date.today().isoformat()
    if DRY_RUN:
        print(f"[dry-run] would create {name}/ and {rel(hub)}")
        return
    with open(hub, "w", encoding="utf-8") as fh:
        fh.write(f"""---
type: hub
subject: {name}
author: assistant
status: growing
confidence: high
gist: "Hub for {name}."
related:
  - "[[index]]"
  - "[[BRAIN]]"
  - "[[bridges]]"
created: {today}
updated: {today}
last_reviewed: {today}
---
# {name} hub

## Projects

## Concepts

## Entities

## Sources

## Episodes

## Syntheses

## Bridges
""")
    print(f"created subject {name}/ with {', '.join(SUBJECT_FOLDERS)} and {rel(hub)}")


# ---------------------------------------------------------------- metrics (evidence for the design)
# usage.jsonl: one line per operation. snapshots.jsonl: one line per reindex (graph growth).
# Token figures are ESTIMATES: characters / 4. Real counts go in actual_*_tokens when an agent
# knows them; otherwise they stay null. Never invent them.
TYPED = ("supports", "contradicts", "part-of", "used-in", "prerequisite-for", "borrows-from", "outputs",
         "instance-of", "analogous-to")
OPS = ("ingest", "query", "reindex", "lint", "suggest", "candidates", "capture", "new-project", "rerank")
USAGE_FIELDS = ["ts", "operation", "agent", "summary", "pages_read", "pages_written", "est_tokens_read",
                "est_tokens_vault", "est_tokens_saved", "hops", "subjects_touched", "cross_subject",
                "new_links", "duration_s", "actual_input_tokens", "actual_output_tokens", "notes", "example"]
GLOBALISH = ("global", "_root", "_brain")


def est_tokens(text):
    """Rough token estimate: ~4 characters per token for English prose and markdown."""
    return (len(text) + 3) // 4


def metrics_dir():
    return os.path.join(BRAIN, "metrics")


def _append_jsonl(name, obj):
    if DRY_RUN:
        return
    os.makedirs(metrics_dir(), exist_ok=True)
    with open(os.path.join(metrics_dir(), name), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _read_jsonl(name):
    path = os.path.join(metrics_dir(), name)
    out = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
    return out


def vault_tokens(pages=None):
    """The 'read everything' baseline: estimated tokens of every brain page."""
    pages = pages if pages is not None else load()[0]
    return est_tokens("".join(read(pg.path) for pg in pages if scanned(pg)))


def log_usage(operation, pages_read=(), pages_written=(), summary="", agent="agent", hops=None,
              new_links=None, duration_s=None, actual_input_tokens=None, actual_output_tokens=None,
              notes="", tool_run=False, example=False, est_read_tokens=None):
    """Append one usage line. Page names are resolved like links; token estimates are computed here."""
    pages, names, aliases = load()
    by_path = {pg.path: pg for pg in pages}
    base = vault_tokens(pages)

    def resolve_all(items):
        found, missing = [], []
        for it in items:
            r = resolve(it, names, aliases)
            (found.append(r) if r else missing.append(it))
        return found, missing

    read_paths, miss_r = resolve_all(pages_read)
    write_paths, miss_w = resolve_all(pages_written)
    subjects = sorted({by_path[p].subject for p in read_paths + write_paths
                       if p in by_path and by_path[p].subject not in GLOBALISH})
    if tool_run:  # a local script read the files; no LLM tokens were spent on them
        est_read, saved = est_read_tokens, None  # except output the agent must then read (a re-rank shortlist)
    else:
        est_read = sum(est_tokens(read(p)) for p in read_paths)
        saved = base - est_read
    rec = {
        "ts": datetime.datetime.now().isoformat(timespec="seconds"),
        "operation": operation, "agent": agent, "summary": summary[:300],
        "pages_read": [os.path.basename(p)[:-3] for p in read_paths],
        "pages_written": [os.path.basename(p)[:-3] for p in write_paths],
        "est_tokens_read": est_read, "est_tokens_vault": base, "est_tokens_saved": saved,
        "hops": hops, "subjects_touched": subjects, "cross_subject": len(subjects) >= 2,
        "new_links": new_links, "duration_s": duration_s,
        "actual_input_tokens": actual_input_tokens, "actual_output_tokens": actual_output_tokens,
        "notes": (notes + (" | not found: " + "; ".join(miss_r + miss_w) if miss_r + miss_w else "")).strip(" |"),
    }
    if example:
        rec["example"] = True
    _append_jsonl("usage.jsonl", rec)
    return rec


def snapshot_record():
    pages, names, aliases, by_path, inbound, broken = graph()
    content = [pg for pg in pages if scanned(pg)]
    subjects = sorted({pg.subject for pg in content if pg.subject not in GLOBALISH})
    links = cross = typed = 0
    for pg in content:
        for k in TYPED:
            v = pg.fm.get(k)
            typed += len(v) if isinstance(v, list) else 0
        for t in pg.links:
            dst = resolve(t, names, aliases)
            if not dst or dst == pg.path:
                continue
            links += 1
            d = by_path.get(dst)
            if d and d.subject != pg.subject and d.subject in subjects and pg.subject in subjects:
                cross += 1
    by_type, by_status, by_subject = defaultdict(int), defaultdict(int), defaultdict(int)
    for pg in content:
        by_type[pg.type or "untyped"] += 1
        st = pg.fm.get("status")
        by_status[st if isinstance(st, str) and st else "-"] += 1
        by_subject[pg.subject] += 1
    orphans = sum(1 for pg in content if not rel(pg.path).startswith("_brain" + os.sep)
                  and not is_protected(pg.path) and pg.type != "hub" and not inbound.get(pg.path))
    return {"ts": datetime.datetime.now().isoformat(timespec="seconds"), "pages": len(content),
            "by_type": dict(by_type), "by_status": dict(by_status), "by_subject": dict(by_subject),
            "links": links, "typed_relations": typed, "cross_subject_links": cross,
            "orphans": orphans, "broken": len(set(broken)), "est_tokens_vault": vault_tokens(pages)}


def cmd_log_usage(a):
    if a.json:
        d = json.loads(a.json)
        op = d.pop("operation", a.op)
    else:
        d, op = {}, a.op
    if op not in OPS:
        sys.exit(f"log-usage: --op must be one of {', '.join(OPS)}")
    split = lambda v: [x.strip() for x in (v if isinstance(v, list) else (v or "").split(";")) if x.strip()]
    kw = dict(pages_read=split(d.get("pages_read", a.pages)), pages_written=split(d.get("pages_written", a.written)),
              summary=d.get("summary", a.summary), agent=d.get("agent", a.agent), hops=d.get("hops", a.hops),
              new_links=d.get("new_links", a.new_links), duration_s=d.get("duration_s", a.duration),
              actual_input_tokens=d.get("actual_input_tokens", a.actual_in),
              actual_output_tokens=d.get("actual_output_tokens", a.actual_out), notes=d.get("notes", a.notes))
    rec = log_usage(op, **kw)
    r, v = rec["est_tokens_read"], rec["est_tokens_vault"]
    print(f"logged {op}: {len(rec['pages_read'])} page(s) read, ~{r} est. tokens vs ~{v} for the whole brain"
          + (f" ({100 * (1 - r / v):.1f}% less)" if v else "")
          + (f"; subjects: {', '.join(rec['subjects_touched'])}" if rec["subjects_touched"] else ""))
    if rec["notes"]:
        print("note: " + rec["notes"])


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    return (xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2) if n else None


def usage_summary(include_examples=True):
    rows = [r for r in _read_jsonl("usage.jsonl") if include_examples or not r.get("example")]
    ops = defaultdict(int)
    for r in rows:
        ops[r.get("operation", "?")] += 1
    measured = [r for r in rows if isinstance(r.get("est_tokens_read"), (int, float))
                and r.get("operation") in ("query", "ingest") and r.get("est_tokens_vault")]
    reads = [r["est_tokens_read"] for r in measured]
    bases = [r["est_tokens_vault"] for r in measured]
    ratios = [r["est_tokens_read"] / r["est_tokens_vault"] for r in measured]
    qi = [r for r in rows if r.get("operation") in ("query", "ingest")]
    return {
        "rows": len(rows), "ops": dict(ops), "measured": len(measured),
        "median_read": _median(reads), "mean_read": (sum(reads) / len(reads)) if reads else None,
        "median_vault": _median(bases), "mean_vault": (sum(bases) / len(bases)) if bases else None,
        "median_read_ratio": _median(ratios),
        "savings_ratio": (1 - sum(reads) / sum(bases)) if bases and sum(bases) else None,
        "cross_subject_rate": (sum(1 for r in qi if r.get("cross_subject")) / len(qi)) if qi else None,
        "new_links": sum(r.get("new_links") or 0 for r in rows),
    }


def _write_csv(path, fields, rows):
    import csv
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (";".join(map(str, v)) if isinstance(v, list) else v) for k, v in r.items()})


def snapshot_rows():
    out = []
    for s in _read_jsonl("snapshots.jsonl"):
        row = {k: s.get(k) for k in ("ts", "pages", "links", "typed_relations", "cross_subject_links",
                                     "orphans", "broken", "est_tokens_vault")}
        for grp in ("by_status", "by_type", "by_subject"):
            for k, v in (s.get(grp) or {}).items():
                row[f"{grp[3:]}:{k}"] = v
        out.append(row)
    return out


# ---------------------------------------------------------------- feedback: is interpolation any good?
# Every suggested bridge the owner accepts or rejects, and every idea they try or drop, is a label.
# Labels go to _brain/metrics/feedback.jsonl with the scores the tool gave at the time, so `stats`
# can report precision overall and per signal (which signal actually predicts a good connection).
IDEA_STATES = ("promising", "tried", "dead")
FEEDBACK_FIELDS = ["ts", "kind", "decision", "a", "b", "subjects", "rel", "reason", "score", "structure",
                   "text", "pattern", "interest", "suggested", "reranked", "page", "example"]


def add_fm_list_item(path, key, value):
    """Append `value` to the frontmatter list `key` (creating it). Adds frontmatter only; body untouched."""
    text = read(path)
    fm, body = split_frontmatter(text)
    item = f'  - "{value}"'
    lines = fm.splitlines() if fm else []
    for i, ln in enumerate(lines):
        m = re.match(rf"^{re.escape(key)}:\s*(.*)$", ln)
        if not m:
            continue
        if value in fm:
            return False
        if m.group(1).strip() in ("", "[]"):
            lines[i] = f"{key}:"
            j = i + 1
            while j < len(lines) and lines[j].startswith("  - "):
                j += 1
            lines.insert(j, item)
        else:  # inline value: turn into a list
            lines[i] = f"{key}:"
            lines.insert(i + 1, f"  - {m.group(1).strip()}")
            lines.insert(i + 2, item)
        break
    else:
        lines += [f"{key}:", item]
    write_file(path, "---\n" + "\n".join(lines) + "\n---\n" + body)
    return True


def set_fm_value(path, key, value):
    text = read(path)
    fm, body = split_frontmatter(text)
    lines = fm.splitlines() if fm else []
    for i, ln in enumerate(lines):
        if re.match(rf"^{re.escape(key)}:", ln):
            lines[i] = f"{key}: {value}"
            break
    else:
        lines.append(f"{key}: {value}")
    write_file(path, "---\n" + "\n".join(lines) + "\n---\n" + body)


def _page_by_name(name, names, aliases, by_path):
    r = resolve(name, names, aliases)
    return by_path.get(r) if r else None


def rejected_pairs():
    """Pairs whose latest bridge decision is 'reject': suggest never proposes them again."""
    last = {}
    for r in _read_jsonl("feedback.jsonl"):
        if r.get("kind") == "bridge":
            last[frozenset((r.get("a", "").lower(), r.get("b", "").lower()))] = r.get("decision")
    return {k for k, v in last.items() if v in ("reject", "agent_rejected")}


def _signals_for(a, b):
    for x, y, sc, st, lx, pt, why in bridge_candidates(top=10 ** 6, keep_rejected=True):
        if {x.path, y.path} == {a.path, b.path}:
            hi = re.search(r"highlighted (\d+)x", why)
            return {"score": round(sc, 3), "structure": round(st, 3), "text": round(lx, 3), "pattern": pt,
                    "interest": int(hi.group(1)) if hi else 0, "suggested": True}
    return {"score": None, "structure": None, "text": None, "pattern": None, "interest": None, "suggested": False}


def _refresh_candidates_block():
    if CAND_START in read(os.path.join(BRAIN, "bridges.md")):
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_suggest(write=True)


def _add_confirmed_line(a, b, rel_name, reason, names):
    path = os.path.join(BRAIN, "bridges.md")
    text = read(path)
    line = (f"- **{a.subject} ↔ {b.subject}:** {wikilink(a.path, names)} → `{rel_name}` → {wikilink(b.path, names)}"
            + (f": {reason}" if reason else "") + f" _(confirmed {datetime.date.today().isoformat()})_")
    if line.split(" _(confirmed")[0] in text:
        return
    m = re.search(r"^## Confirmed[ \t]*\n", text, re.M)
    if m:
        nxt = re.search(r"^## ", text[m.end():], re.M)
        end = m.end() + (nxt.start() if nxt else len(text) - m.end())
        section = text[m.end():end].rstrip("\n")
        new = text[:m.end()] + (section + "\n" if section.strip() else "\n") + line + "\n\n" + text[end:].lstrip("\n")
    else:
        c = re.search(r"^## Candidates", text, re.M) or re.search(re.escape(BL_START), text)
        at = c.start() if c else len(text)
        new = text[:at].rstrip("\n") + "\n\n## Confirmed\n\n" + line + "\n\n" + text[at:]
    write_file(path, new)


def cmd_bridge(decision, a_name, b_name, rel_name="related", reason=""):
    pages, names, aliases, by_path, inbound, broken = graph()
    a, b = (_page_by_name(n, names, aliases, by_path) for n in (a_name, b_name))
    missing = [n for n, p in ((a_name, a), (b_name, b)) if p is None]
    if missing:
        sys.exit("bridge: no page named " + ", ".join(f"'{m}'" for m in missing))
    sig = _signals_for(a, b)
    key = frozenset((a.name.lower(), b.name.lower()))
    sig["reranked"] = any(r.get("decision") == "agent_kept" and frozenset((r.get("a", "").lower(), r.get("b", "").lower())) == key
                          for r in _read_jsonl("feedback.jsonl"))
    if decision == "accept":
        if rel_name == "analogous-to":
            print("note: analogous-to also needs 'alike:' and 'differs:' lines in the body (lint checks)")
        src, dst = (a, b) if not is_protected(a.path) else (b, a)
        if is_protected(src.path):
            sys.exit("bridge: both pages are frozen; add the link by hand")
        added = add_fm_list_item(src.path, rel_name, f"[[{dst.name}]]")
        _add_confirmed_line(a, b, rel_name, reason, names)
        print(f"accepted: {src.name} → {rel_name} → {dst.name}" + ("" if added else " (link already there)"))
    else:
        print(f"rejected: {a.name} ↔ {b.name}; suggest won't propose it again")
    _append_jsonl("feedback.jsonl", {"ts": datetime.datetime.now().isoformat(timespec="seconds"), "kind": "bridge", "decision": decision, "a": a.name, "b": b.name,
                                     "subjects": [a.subject, b.subject], "rel": rel_name if decision == "accept" else None,
                                     "reason": reason or None, **sig})
    _refresh_candidates_block()


def cmd_idea(page_name, state, reason=""):
    pages, names, aliases, by_path, inbound, broken = graph()
    pg = _page_by_name(page_name, names, aliases, by_path)
    if pg is None:
        sys.exit(f"idea: no page named '{page_name}'")
    if pg.type not in ("idea", "project"):
        sys.exit(f"idea: '{pg.name}' is a {pg.type or 'untyped'} page; mark idea or project pages")
    if is_protected(pg.path):
        sys.exit(f"idea: '{pg.name}' is frozen")
    set_fm_value(pg.path, "idea_status", state)
    set_fm_value(pg.path, "updated", datetime.date.today().isoformat())
    _append_jsonl("feedback.jsonl", {"ts": datetime.datetime.now().isoformat(timespec="seconds"), "kind": "idea", "decision": state, "page": pg.name,
                                     "subjects": [pg.subject], "reason": reason or None})
    print(f"{pg.name}: idea_status → {state}")


def feedback_summary():
    rows = _read_jsonl("feedback.jsonl")
    last = {}
    for r in rows:
        if r.get("kind") == "bridge" and r.get("decision") in ("accept", "reject"):
            last[frozenset((r.get("a", "").lower(), r.get("b", "").lower()))] = r
    bridges = list(last.values())
    split = {}
    for flag in (True, False):
        grp = [r for r in bridges if bool(r.get("reranked")) == flag]
        split[flag] = (sum(1 for r in grp if r.get("decision") == "accept"), len(grp))
    agent = Counter(r.get("decision") for r in rows if r.get("decision") in ("agent_kept", "agent_rejected"))
    acc = [r for r in bridges if r.get("decision") == "accept"]
    by_signal = {}
    for sig in ("structure", "text", "pattern", "interest"):
        hit = [r for r in bridges if (r.get(sig) or 0) > 0]
        by_signal[sig] = (sum(1 for r in hit if r.get("decision") == "accept"), len(hit))
    ideas = {}
    for r in rows:
        if r.get("kind") == "idea":
            ideas[r.get("page")] = r.get("decision")
    backlog = 0
    bpath = os.path.join(BRAIN, "bridges.md")
    if os.path.exists(bpath):
        m = CAND_RE.search(read(bpath))
        backlog = len(re.findall(r"^- \[\[", m.group(0), re.M)) if m else 0
    return {"reviewed": len(bridges), "accepted": len(acc),
            "precision": (len(acc) / len(bridges)) if bridges else None,
            "suggested_reviewed": sum(1 for r in bridges if r.get("suggested")),
            "by_signal": by_signal, "ideas": dict(Counter(ideas.values())), "backlog": backlog,
            "rerank_split": split, "agent": dict(agent),
            "dedupe": dict(Counter(r.get("decision") for r in rows if r.get("kind") == "dedupe")),
            "examples": any(r.get("example") for r in rows), "rows": rows}


# ---------------------------------------------------------------- board (read-only awareness of the owner's task boards)
CARD_RE = re.compile(r"^\s*[-*] \[([ xX])\] (.+)$")


def board_cards(pages):
    """Cards on every task board in the vault, frozen ones included. Reads only; never writes a board."""
    out = []
    for pg in pages:
        if not is_board(pg):
            continue
        column = ""
        for line in pg.body.splitlines():
            h = re.match(r"^#{1,6}\s+(.+)$", line)
            if h:
                column = h.group(1).strip()
                continue
            m = CARD_RE.match(line)
            if m:
                raw = m.group(2).strip()
                plain = re.sub(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]", lambda x: x.group(2) or x.group(1), raw)
                plain = re.sub(r"[*_`]|(?<!\w)#[\w/-]+", "", plain).strip()
                out.append({"board": rel(pg.path), "column": column, "done": m.group(1) != " ",
                            "text": plain, "links": [t for t in extract_links(raw)]})
    return out


def cmd_board(query="", top=8, show_done=False):
    pages, names, aliases, by_path, inbound, broken = graph()
    cards = [c for c in board_cards(pages)
             if show_done or not (c["done"] or c["column"].strip().lower() in ("archive", "archived"))]
    if not cards:
        print("No task boards found (a page whose lines are mostly `- [ ]` cards).")
        return
    if not query:
        for b in sorted({c["board"] for c in cards}):
            print(f"# {b} — read-only")
            col = None
            for c in (x for x in cards if x["board"] == b):
                if c["column"] != col:
                    col = c["column"]
                    print(f"\n## {col or '(no column)'}")
                print(f"- {'[x] ' if c['done'] else ''}{c['text'][:120]}")
            print()
        return
    target = _page_by_name(query, names, aliases, by_path)
    # what the page is about: its name, gist, aliases and the names it links to (not its whole body)
    qtext = query if target is None else " ".join([target.name, target.gist(), " ".join(aliases_of(target)),
                                                   " ".join(target.links)])
    near = set()
    if target is not None:
        nbr = neighbours(pages, names, aliases, by_path)
        near = nbr.get(target.path, set())
    content = [pg for pg in pages if scanned(pg)]
    df = Counter(t for pg in content for t in set(tokens(pg.name + " " + pg.body)))
    idf = lambda t: math.log((1 + len(content)) / (1 + df.get(t, 0)))
    qt = {t for t in tokens(qtext) if not t.isdigit()}
    scored = []
    for c in cards:
        ct = {t for t in tokens(c["text"]) if not t.isdigit()}
        shared = sorted((t for t in ct if t in qt), key=lambda t: -idf(t))
        hits = [resolve(l, names, aliases) for l in c["links"]]
        direct = target is not None and target.path in hits
        via = next((by_path[h].name for h in hits if h in near), None)
        words = sum(idf(t) for t in shared) if target is not None else (len(shared) >= min(2, len(qt))) * 9
        score = (3 if direct else 0) + (1.5 if via else 0) + words
        if score >= 1.0:
            why = "links to it" if direct else f"via [[{via}]]" if via else "shared: " + ", ".join(shared[:5])
            scored.append((score, c, why))
    scored.sort(key=lambda x: -x[0])
    label = target.name if target else f"“{query}”"
    print(f"# cards related to {label} ({len(scored)} of {len(cards)} open card(s); boards are read-only)")
    for sc, c, why in scored[:top]:
        print(f"- [{c['column']}] {c['text'][:110]}  — {why}  ({c['board']})")
    if not scored:
        print("- none; if this is new work, suggest a card to the owner (never add it yourself)")


# ---------------------------------------------------------------- semantic re-rank (the agent judges meaning)
# brain.py finds candidates by words and structure; the agent you already use reads a compact
# shortlist (gists, aliases, scores) and judges which are really the same idea or a real bridge.
# No model download, no service. Verdicts are logged so `stats` can compare precision with and without it.
DEDUPE_VERDICTS = ("same", "narrower", "broader", "analogous", "new")


def rerank_cfg():
    c = dict(DEFAULT_CONFIG["semantic_rerank"])
    c.update(CFG.get("semantic_rerank") or {})
    return c


def _require_rerank():
    if not rerank_cfg().get("enabled"):
        sys.exit("semantic re-rank is off (config.json → semantic_rerank.enabled). "
                 "Turn it on, or use plain `candidates` / `suggest`.")


def _card(pg, scores):
    al = ", ".join(aliases_of(pg)[:5])
    return (f"- **{pg.name}** ({pg.type or 'untyped'}, {pg.subject}) — {pg.gist() or '(no gist)'}"
            + (f" · aka {al}" if al else "") + f" · {scores}")


def _log_shortlist(kind, text, summary):
    log_usage("rerank", agent="brain.py", tool_run=True, summary=summary, est_read_tokens=est_tokens(text),
              notes=f"{kind} shortlist for the agent to judge")


def cmd_candidates_shortlist(query, gist="", pattern=None):
    _require_rerank()
    n = rerank_cfg()["shortlist"]
    rows = lookup_candidates(query, gist, pattern, n)
    out = [f"# re-rank: is “{query}” already here?" + (f" — {gist}" if gist else ""),
           "Read the gists. For each page that matters, judge: same · narrower · broader · analogous · new. "
           "Record the decision: `brain.py rerank dedupe \"<new>\" \"<page>\" <verdict>`.", ""]
    out += [_card(pg, f"name {ns:.2f} · text {lx:.2f}" + (f" · pattern {pb:.0f}" if pattern else ""))
            for sc, ns, lx, pb, pg in rows] or ["- nothing close: a new page"]
    text = "\n".join(out)
    print(text)
    _log_shortlist("dedupe", text, query)


def cmd_suggest_shortlist():
    _require_rerank()
    n = rerank_cfg()["bridge_candidates"]
    rows = bridge_candidates(n)
    out = [f"# re-rank: {len(rows)} bridge candidate(s) — keep only connections a researcher would find useful",
           "For each: `brain.py rerank bridge keep|drop \"<A>\" \"<B>\" --reason \"…\"`. "
           "Dropped pairs are hidden from the owner and logged as agent_rejected.", ""]
    for i, (a, b, sc, st, lx, pt, why) in enumerate(rows, 1):
        out.append(f"{i}. {a.name} ({a.subject}) ↔ {b.name} ({b.subject}) — score {sc:.2f} "
                   f"(structure {st:.2f} · text {lx:.2f} · pattern {pt:.0f}){' — ' + why if why else ''}")
        out.append("   " + _card(a, "").strip("- ·").strip())
        out.append("   " + _card(b, "").strip("- ·").strip())
    if not rows:
        out.append("- no candidates yet")
    text = "\n".join(out)
    print(text)
    _log_shortlist("bridge", text, f"{len(rows)} bridge candidates")


def cmd_rerank(kind, args, reason=""):
    _require_rerank()
    pages, names, aliases, by_path, inbound, broken = graph()
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    if kind == "bridge":
        verdict, a_name, b_name = args
        a, b = (_page_by_name(x, names, aliases, by_path) for x in (a_name, b_name))
        if a is None or b is None:
            sys.exit("rerank: no page named " + (a_name if a is None else b_name))
        decision = "agent_kept" if verdict == "keep" else "agent_rejected"
        _append_jsonl("feedback.jsonl", {"ts": ts, "kind": "bridge", "decision": decision, "a": a.name, "b": b.name,
                                         "subjects": [a.subject, b.subject], "reason": reason or None,
                                         "reranked": True, **_signals_for(a, b)})
        print(f"{decision}: {a.name} ↔ {b.name}")
        if decision == "agent_rejected":
            _refresh_candidates_block()
    else:  # dedupe
        new, page, verdict = args
        pg = _page_by_name(page, names, aliases, by_path)
        _append_jsonl("feedback.jsonl", {"ts": ts, "kind": "dedupe", "decision": verdict, "a": new,
                                         "b": pg.name if pg else page, "reason": reason or None, "reranked": True})
        print(f"dedupe: {new} → {verdict} {pg.name if pg else page}")


def cmd_metrics(a):
    """`stats`: usage summary + graph growth; --csv DIR exports both tables; --pages shows page counts."""
    if a.pages_table:
        return cmd_stats()
    s = usage_summary()
    fmt = lambda x, pct=False: "n/a" if x is None else (f"{100 * x:.1f}%" if pct else f"{x:,.0f}")
    print(f"# Leon stats — {s['rows']} usage line(s) in _brain/metrics/usage.jsonl")
    print("\n## Operations")
    for k in sorted(s["ops"]):
        print(f"- {k}: {s['ops'][k]}")
    print(f"\n## Retrieval (query + ingest with estimates: {s['measured']})")
    print(f"- est. tokens read per operation: median {fmt(s['median_read'])}, mean {fmt(s['mean_read'])}")
    print(f"- 'read everything' baseline:      median {fmt(s['median_vault'])}, mean {fmt(s['mean_vault'])}")
    print(f"- savings ratio (1 - read/baseline, pooled): {fmt(s['savings_ratio'], True)}")
    print(f"- cross-subject rate (answers drawing on 2+ subjects): {fmt(s['cross_subject_rate'], True)}")
    print(f"- new links logged: {s['new_links']}")
    snaps = snapshot_rows()
    if snaps:
        f, l = snaps[0], snaps[-1]
        print(f"\n## Graph growth ({len(snaps)} snapshot(s), {f['ts'][:10]} → {l['ts'][:10]})")
        for k in ("pages", "links", "typed_relations", "cross_subject_links", "orphans", "est_tokens_vault"):
            print(f"- {k}: {f[k]} → {l[k]}")
        sts = sorted({k for r in snaps for k in r if k.startswith("status:")})
        print("- pages by status: " + ", ".join(f"{k[7:]} {f.get(k, 0)} → {l.get(k, 0)}" for k in sts))
    fb = feedback_summary()
    print(f"\n## Interpolation quality (feedback.jsonl: {len(fb['rows'])} line(s))")
    pct = lambda n, d: f"{100 * n / d:.0f}% ({n}/{d})" if d else "n/a"
    print(f"- bridges reviewed: {fb['reviewed']} ({fb['suggested_reviewed']} had been suggested); "
          f"precision {pct(fb['accepted'], fb['reviewed'])}")
    print("- precision when a signal fired: " + ", ".join(f"{k} {pct(*v)}" for k, v in fb["by_signal"].items()))
    rs = fb["rerank_split"]
    print(f"- precision with agent re-rank {pct(*rs[True])} · without {pct(*rs[False])}; agent kept "
          f"{fb['agent'].get('agent_kept', 0)}, dropped {fb['agent'].get('agent_rejected', 0)}"
          + ("" if rerank_cfg().get("enabled") else " (re-rank is off)"))
    rr = [x for x in _read_jsonl("usage.jsonl") if x.get("operation") == "rerank"]
    if rr:
        tot = sum(x.get("est_tokens_read") or 0 for x in rr)
        print(f"- re-rank cost: {len(rr)} shortlist(s), ~{tot:,} est. tokens read by the agent (~{tot // len(rr):,} each)")
    if fb["dedupe"]:
        print("- re-rank dedupe verdicts: " + ", ".join(f"{k} {v}" for k, v in sorted(fb["dedupe"].items())))
    print(f"- review backlog: {fb['backlog']} unreviewed candidate(s) in bridges.md")
    print("- ideas: " + (", ".join(f"{k} {v}" for k, v in sorted(fb["ideas"].items())) or "none marked"))
    if any(r.get("example") for r in _read_jsonl("usage.jsonl")) or fb["examples"]:
        print("\n(includes lines marked \"example\": true — demo data, not real usage)")
    if a.csv:
        usage = _read_jsonl("usage.jsonl")
        _write_csv(os.path.join(a.csv, "usage.csv"), USAGE_FIELDS, usage)
        cols = []
        for r in snaps:
            cols += [k for k in r if k not in cols]
        _write_csv(os.path.join(a.csv, "snapshots.csv"), cols, snaps)
        _write_csv(os.path.join(a.csv, "feedback.csv"), FEEDBACK_FIELDS, fb["rows"])
        print(f"\nCSV written: {os.path.join(a.csv, 'usage.csv')}, {os.path.join(a.csv, 'snapshots.csv')}, "
              f"{os.path.join(a.csv, 'feedback.csv')}")


# ---------------------------------------------------------------- survey (read-only, for adopting an existing vault)
INLINE_TAG_RE = re.compile(r"(?<![\w#/&])#([A-Za-z][\w/-]*)")
MDLINK_RE = re.compile(r"(?<!!)\[[^\]\n]+\]\((?!https?:)[^)\n]+\.md\)")


TASK_RE = re.compile(r"^\s*[-*] \[[ xX]\] ", re.M)


def is_board(pg):
    """A task board or other plugin-managed page: an agent should freeze it, not edit it."""
    if any(str(k).endswith("-plugin") for k in pg.fm):
        return True
    lines = [l for l in pg.body.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    return len(lines) >= 2 and len(TASK_RE.findall(pg.body)) / len(lines) >= 0.6


def cmd_survey(top=10):
    """Read-only inventory of an existing folder before adopting Leon. Writes nothing."""
    pages, names, aliases = load()
    files = [p for p in walk_files() if not is_skipped(p)]
    by_dir = defaultdict(lambda: defaultdict(int))
    for f in files:
        top_dir = rel(f).split(os.sep)[0] if os.sep in rel(f) else "(root)"
        ext = os.path.splitext(f)[1].lower() or "(none)"
        by_dir[top_dir][".md" if ext == ".md" else ".pdf" if ext == ".pdf" else "other"] += 1
    pages = [pg for pg in pages if not is_skipped(pg.path) and not rel(pg.path).startswith("_brain" + os.sep)]
    print(f"# survey — {ROOT} — read-only, nothing written")
    print("\n## Tree (top level: md / pdf / other)")
    for d in sorted(by_dir):
        c = by_dir[d]
        print(f"- {d}: {c['.md']} / {c['.pdf']} / {c['other']}")
    wl = sum(len(pg.links) for pg in pages)
    ml = sum(len(MDLINK_RE.findall(pg.body)) for pg in pages)
    with_fm = sum(1 for pg in pages if pg.fm)
    typed = sum(1 for pg in pages if pg.type)
    tags = defaultdict(int)
    for pg in pages:
        t = pg.fm.get("tags")
        for x in (t if isinstance(t, list) else [t] if isinstance(t, str) and t else []):
            tags[x] += 1
        for x in INLINE_TAG_RE.findall(FENCE_RE.sub("", pg.body)):
            tags["#" + x] += 1
    print("\n## Conventions")
    print(f"- pages: {len(pages)}; with frontmatter: {with_fm}; with `type:`: {typed}")
    print(f"- links: {wl} [[wikilinks]], {ml} [markdown](links.md)")
    print("- tags: " + (", ".join(f"{k} ({v})" for k, v in sorted(tags.items(), key=lambda kv: -kv[1])[:top]) or "none"))
    boards = [rel(pg.path) for pg in pages if is_board(pg)]
    empty = [rel(pg.path) for pg in pages if not read(pg.path).strip()]
    print("\n## Freeze candidates (task boards, plugin-managed pages; confirm and add to config.json)")
    for b in boards or ["none found"]:
        print(f"- {b}")
    _, _, _, by_path, inbound, broken = graph()
    targets = defaultdict(set)
    for src, t, _note in broken:
        targets[t].add(src)
    print(f"\n## Missing link targets ({len(targets)}) — seed-page candidates, most-referenced first")
    for t, srcs in sorted(targets.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))[:top]:
        print(f"- [[{t}]] ← {len(srcs)} page(s)")
    orphans = sorted(rel(pg.path) for pg in pages if not inbound.get(pg.path) and pg.fm.get("type") != "hub"
                     and not is_board(pg))
    print(f"\n## Orphans ({len(orphans)})")
    for o in orphans[:top]:
        print(f"- {o}")
    dups = {n: sorted({p for p in ps if p.endswith(".md")}) for n, ps in names.items() if not n.endswith(".md")}
    dups = {n: ps for n, ps in dups.items() if len(ps) > 1}
    print(f"\n## Duplicate basenames vault-wide ({len(dups)})")
    for n, ps in sorted(dups.items())[:top]:
        print(f"- {n}: " + ", ".join(os.path.relpath(p, VAULT) for p in ps))
    tf = Tfidf({pg.path: tokens(summary_text(pg)) for pg in pages})
    near = []
    for i, a in enumerate(pages):
        for b in pages[i + 1:]:
            ns, lx = name_sim(a.name, b), Tfidf.cos(tf.vecs[a.path], tf.vecs[b.path])
            if 0.5 * ns + 0.5 * lx >= 0.5 and (ns >= 0.5 or lx >= 0.5):
                near.append((0.5 * ns + 0.5 * lx, rel(a.path), rel(b.path)))
    print(f"\n## Near-duplicates ({len(near)})")
    for sc, a, b in sorted(near, reverse=True)[:top]:
        print(f"- {a} ~ {b} ({sc:.2f})")
    print(f"\n## Empty files ({len(empty)}) — list for the owner, never delete")
    for e in empty[:top]:
        print(f"- {e}")
    filters = []
    app = os.path.join(VAULT, ".obsidian", "app.json")
    if os.path.exists(app):
        try:
            with open(app, encoding="utf-8") as fh:
                filters = json.load(fh).get("userIgnoreFilters", [])
        except ValueError:
            pass
    print("\n## Obsidian ignore filters (avoid these in new page names)")
    for f in filters or ["none"]:
        print(f"- {f}")


def cmd_stats():
    pages, *_ = graph()
    c = defaultdict(int)
    for pg in pages:
        if not is_skipped(pg.path):
            c[(pg.subject, pg.type or "-", pg.fm.get("status") or "-")] += 1
    for k in sorted(c):
        print("\t".join(map(str, k)), c[k], sep="\t")


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="brain.py", description="Maintain a Leon brain (Obsidian + agent-maintained wiki).")
    ap.add_argument("command", choices=["reindex", "lint", "links", "stats", "suggest", "new-subject",
                                       "log-usage", "candidates", "survey", "highlights", "bridge", "idea", "board", "rerank"])
    ap.add_argument("name", nargs="?", help="subject name (new-subject), name/phrase (candidates, board), PDF or folder (highlights); accept|reject (bridge); mark (idea)")
    ap.add_argument("more", nargs="*", help='bridge: accept|reject "A" "B"; idea: mark "PAGE" promising|tried|dead')
    ap.add_argument("--rel", default="related", help="bridge accept: relation to add (default related)")
    ap.add_argument("--reason", default="", help="bridge/idea: why, in a few words")
    ap.add_argument("--gist", default="", help="candidates: one-line description of the new idea")
    ap.add_argument("--pattern", help="candidates: bonus for pages that are instances of this pattern")
    ap.add_argument("--root", help="folder that contains _brain/ (default: inferred from this file)")
    ap.add_argument("--vault", help="Obsidian vault root for link resolution (default: auto-detect .obsidian/)")
    ap.add_argument("--dry-run", action="store_true", help="report what would change, write nothing")
    ap.add_argument("--write", action="store_true", help="suggest: write candidates into bridges.md; highlights: file them into the source note")
    ap.add_argument("--all", action="store_true", help="board: include done cards")
    ap.add_argument("--shortlist", action="store_true", help="candidates/suggest: compact list for the agent to re-rank by meaning")
    ap.add_argument("--top", type=int, help="suggest (default 15) / candidates (default 8): rows to show")
    ap.add_argument("--csv", metavar="DIR", help="stats: also export usage.csv and snapshots.csv to DIR")
    ap.add_argument("--pages-table", action="store_true", help="stats: page counts by subject/type/status instead")
    g = ap.add_argument_group("log-usage")
    g.add_argument("--op", choices=OPS, default="query")
    g.add_argument("--pages", default="", help='pages actually read, separated by ";"')
    g.add_argument("--written", default="", help='pages written, separated by ";"')
    g.add_argument("--summary", default="", help="short question or item summary (redact freely)")
    g.add_argument("--agent", default="agent", help="generic agent/session label")
    g.add_argument("--hops", type=int, help="link distance walked from the entry pages")
    g.add_argument("--new-links", type=int, help="links added")
    g.add_argument("--duration", type=float, help="seconds, if known")
    g.add_argument("--actual-in", type=int, help="real input tokens, only if the agent knows them")
    g.add_argument("--actual-out", type=int, help="real output tokens, only if the agent knows them")
    g.add_argument("--notes", default="")
    g.add_argument("--json", nargs="?", const="", default=None,
                   help="log-usage: all of the above as one JSON object; highlights: print JSON (no value)")
    a = ap.parse_args(argv)
    configure(a.root, a.vault, a.dry_run)
    if a.command == "reindex":
        cmd_reindex()
        log_usage("reindex", agent="brain.py", tool_run=True, summary="rebuild index, backlinks, candidates")
    elif a.command == "lint":
        cmd_lint()
        log_usage("lint", agent="brain.py", tool_run=True, summary="health report")
    elif a.command == "links":
        cmd_links()
    elif a.command == "stats":
        cmd_metrics(a)
    elif a.command == "suggest" and a.shortlist:
        cmd_suggest_shortlist()
    elif a.command == "rerank":
        if a.name == "bridge" and len(a.more) == 3 and a.more[0] in ("keep", "drop"):
            cmd_rerank("bridge", a.more, a.reason)
        elif a.name == "dedupe" and len(a.more) == 3 and a.more[2] in DEDUPE_VERDICTS:
            cmd_rerank("dedupe", a.more, a.reason)
        else:
            ap.error('usage: rerank bridge keep|drop "A" "B" [--reason T]  |  rerank dedupe "NEW" "PAGE" '
                     + "|".join(DEDUPE_VERDICTS))
    elif a.command == "suggest":
        cmd_suggest(write=a.write, top=a.top or 15)
        log_usage("suggest", agent="brain.py", tool_run=True, summary=f"top {a.top or 15} candidates")
    elif a.command == "board":
        cmd_board(a.name or "", a.top or 8, a.all)
    elif a.command == "bridge":
        if a.name not in ("accept", "reject") or len(a.more) != 2:
            ap.error('usage: bridge accept|reject "PAGE A" "PAGE B" [--rel RELATION] [--reason TEXT]')
        cmd_bridge(a.name, a.more[0], a.more[1], a.rel, a.reason)
    elif a.command == "idea":
        if a.name != "mark" or len(a.more) != 2 or a.more[1] not in IDEA_STATES:
            ap.error('usage: idea mark "PAGE" promising|tried|dead [--reason TEXT]')
        cmd_idea(a.more[0], a.more[1], a.reason)
    elif a.command == "highlights":
        cmd_highlights(a.name, as_json=a.json is not None, write=a.write, top=a.top or 15)
        if a.name and a.write:
            log_usage("ingest", agent="brain.py", tool_run=True, summary="file PDF highlights")
    elif a.command == "survey":
        cmd_survey(a.top or 10)
    elif a.command == "candidates":
        if not a.name:
            ap.error('candidates needs a NAME or phrase, e.g. candidates "sourdough starter"')
        if a.shortlist:
            cmd_candidates_shortlist(a.name, a.gist, a.pattern)
        else:
            cmd_candidates(a.name, a.gist, a.pattern, a.top or 8)
    elif a.command == "log-usage":
        cmd_log_usage(a)
    elif a.command == "new-subject":
        if not a.name:
            ap.error("new-subject needs a NAME")
        cmd_new_subject(a.name)


if __name__ == "__main__":
    main()
