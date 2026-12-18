"""Stdlib unittest suite for _brain/tools/brain.py. Run: python3 -m unittest discover -s tests -v"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
import sys
sys.path.insert(0, HERE)  # make_demo_pdf
TOOL = os.path.join(HERE, "..", "_brain", "tools", "brain.py")
spec = importlib.util.spec_from_file_location("brain", TOOL)
brain = importlib.util.module_from_spec(spec)
spec.loader.exec_module(brain)


def page(root, rel, body, fm=None):
    fm = fm if fm is not None else {"type": "concept", "subject": rel.split("/")[0], "author": "owner"}
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    head = "---\n" + "".join(f"{k}: {v}\n" for k, v in fm.items()) + "---\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(head + body)
    return path


def readf(path, mode="r"):
    with open(path, mode) as fh:
        return fh.read()


def run(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        fn(*a, **k)
    return buf.getvalue()


def snapshot(root):
    """Hashes of every file except the append-only metrics logs."""
    out = {}
    for d, _, fs in os.walk(root):
        if os.sep + "metrics" in d:
            continue
        for f in fs:
            p = os.path.join(d, f)
            out[p] = hashlib.sha256(readf(p, "rb")).hexdigest()
    return out


class BrainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "_brain"))
        with open(os.path.join(self.root, "_brain", "index.md"), "w") as fh:
            fh.write("# Index\n\n<!-- index:start -->\n<!-- index:end -->\n")
        with open(os.path.join(self.root, "_brain", "bridges.md"), "w") as fh:
            fh.write("---\ntype: synthesis\nsubject: global\nauthor: assistant\n---\n# Bridges\n")

    def tearDown(self):
        self.tmp.cleanup()

    def cfg(self, **extra):
        with open(os.path.join(self.root, "_brain", "config.json"), "w") as fh:
            json.dump(extra, fh)

    def broken(self):
        brain.configure(self.root)
        return {t for _, t, _ in brain.graph()[5]}

    # ---- link resolution
    def test_case_insensitive_resolution(self):
        page(self.root, "chem/concepts/Maillard reaction.md", "x")
        page(self.root, "cook/concepts/Searing.md", "see [[maillard REACTION]]")
        self.assertEqual(self.broken(), set())

    def test_aliases_are_not_followed(self):
        page(self.root, "chem/concepts/Maillard reaction.md", "x",
             {"type": "concept", "subject": "chem", "author": "owner", "aliases": "browning"})
        page(self.root, "cook/concepts/Searing.md", "see [[browning]]")
        self.assertEqual(self.broken(), {"browning"})

    def test_path_links_and_ambiguous_names(self):
        page(self.root, "a/concepts/Notes.md", "x")
        page(self.root, "b/concepts/Notes.md", "y")
        page(self.root, "c/concepts/User.md", "[[Notes]] and [[b/concepts/Notes|Notes]]")
        brain.configure(self.root)
        pages, names, aliases, *_ = brain.graph()
        self.assertEqual(brain.resolve("b/concepts/Notes", names, aliases),
                         os.path.join(self.root, "b/concepts/Notes.md"))
        amb = [t for _, t, _ in brain.graph.ambiguous]
        self.assertEqual(amb, ["Notes"])  # only the bare link is ambiguous

    def test_links_in_code_are_ignored(self):
        page(self.root, "a/concepts/A.md", "`[[Nope]]` and\n```\n[[AlsoNope]]\n```\n")
        self.assertEqual(self.broken(), set())

    # ---- backlinks
    def test_backlinks_written_and_idempotent(self):
        a = page(self.root, "a/concepts/A.md", "links [[B]]\n")
        b = page(self.root, "b/concepts/B.md", "nothing\n")
        brain.configure(self.root)
        run(brain.cmd_reindex)
        self.assertIn("[[A]]", readf(b))
        before = snapshot(self.root)
        run(brain.cmd_reindex)
        self.assertEqual(before, snapshot(self.root), "second reindex changed files")
        self.assertEqual(readf(a).count("<!-- backlinks:start -->"), 1)

    def test_markers_only_count_on_their_own_line(self):
        prose = "Text mentions `<!-- backlinks:start -->` inline and keeps going.\nMore text.\n"
        p = page(self.root, "a/concepts/Doc.md", prose)
        page(self.root, "b/concepts/Other.md", "[[Doc]]\n")
        brain.configure(self.root)
        run(brain.cmd_reindex)
        text = readf(p)
        self.assertIn(prose, text)          # prose intact
        self.assertTrue(text.rstrip().endswith("<!-- backlinks:end -->"))

    # ---- protection
    def test_frozen_files_are_never_written(self):
        self.cfg(frozen_files=["work/board.md"], frozen_dirs=["board_notes"])
        board = page(self.root, "work/board.md", "[[Card]]\n")
        card = page(self.root, "work/board_notes/Card.md", "card\n")
        page(self.root, "work/concepts/Idea.md", "[[board]] [[Card]]\n")
        sums = {p: hashlib.sha256(readf(p, "rb")).hexdigest() for p in (board, card)}
        brain.configure(self.root)
        run(brain.cmd_reindex)
        for p, h in sums.items():
            self.assertEqual(h, hashlib.sha256(readf(p, "rb")).hexdigest(), p)
        with self.assertRaises(RuntimeError):
            brain.write_file(board, "x")

    def test_dry_run_writes_nothing(self):
        page(self.root, "a/concepts/A.md", "[[B]]\n")
        page(self.root, "b/concepts/B.md", "x\n")
        before = snapshot(self.root)
        brain.configure(self.root, dry_run=True)
        out = run(brain.cmd_reindex)
        self.assertIn("[dry-run]", out)
        self.assertEqual(before, snapshot(self.root))

    # ---- interpolation
    def test_suggest_finds_unlinked_cross_subject_mention(self):
        page(self.root, "chem/concepts/Emulsions.md", "x\n")
        page(self.root, "cook/concepts/Vinaigrette.md", "this is basically one of those emulsions\n")
        brain.configure(self.root)
        names = {(a.name, b.name) for a, b, *_ in brain.bridge_candidates()}
        self.assertTrue({("Vinaigrette", "Emulsions"), ("Emulsions", "Vinaigrette")} & names)

    def test_corrections_lint(self):
        page(self.root, "_brain/self/corrections log.md",
             "### C-001 — 2026-01-01 — t\n- **Rule:** do x\n- **Scope:**\n",
             {"type": "self", "subject": "global", "author": "assistant"})
        brain.configure(self.root)
        out = run(brain.cmd_lint)
        self.assertIn("C-001 — 2026-01-01 — t: missing Scope", out)


    # ---- metrics
    def test_token_estimate(self):
        self.assertEqual(brain.est_tokens(""), 0)
        self.assertEqual(brain.est_tokens("abcd"), 1)
        self.assertEqual(brain.est_tokens("abcde"), 2)

    def test_log_usage_savings_and_subjects(self):
        page(self.root, "chem/concepts/Emulsions.md", "e" * 400)
        page(self.root, "cook/concepts/Vinaigrette.md", "v" * 400)
        page(self.root, "cook/concepts/Big.md", "b" * 4000)
        brain.configure(self.root)
        rec = brain.log_usage("query", ["Emulsions", "vinaigrette", "Missing page"], summary="q")
        self.assertEqual(rec["pages_read"], ["Emulsions", "Vinaigrette"])
        self.assertTrue(rec["cross_subject"])
        self.assertEqual(rec["subjects_touched"], ["chem", "cook"])
        self.assertEqual(rec["est_tokens_saved"], rec["est_tokens_vault"] - rec["est_tokens_read"])
        self.assertGreater(rec["est_tokens_saved"], 0)
        self.assertIsNone(rec["actual_input_tokens"])          # never invented
        self.assertIn("Missing page", rec["notes"])
        rows = brain._read_jsonl("usage.jsonl")
        self.assertEqual(len(rows), 1)

    def test_tool_runs_have_no_token_estimate(self):
        page(self.root, "a/concepts/A.md", "x")
        brain.configure(self.root)
        rec = brain.log_usage("lint", agent="brain.py", tool_run=True)
        self.assertIsNone(rec["est_tokens_read"])
        self.assertIsNone(brain.usage_summary()["savings_ratio"])

    def test_stats_summary_and_csv(self):
        page(self.root, "a/concepts/A.md", "a" * 400)
        page(self.root, "b/concepts/B.md", "b" * 1200)
        brain.configure(self.root)
        brain.log_usage("query", ["A"])
        brain.log_usage("query", ["A", "B"])
        run(brain.cmd_reindex)                     # also appends a snapshot
        s = brain.usage_summary()
        self.assertEqual(s["ops"], {"query": 2})
        self.assertAlmostEqual(s["cross_subject_rate"], 0.5)
        self.assertTrue(0 < s["savings_ratio"] < 1)
        out = os.path.join(self.root, "export")
        args = type("A", (), {"pages_table": False, "csv": out})()
        text = run(brain.cmd_metrics, args)
        self.assertIn("savings ratio", text)
        import csv
        with open(os.path.join(out, "usage.csv"), newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["pages_read"], "A;B")
        with open(os.path.join(out, "snapshots.csv"), newline="") as fh:
            snaps = list(csv.DictReader(fh))
        self.assertEqual(len(snaps), 1)
        self.assertIn("status:-", snaps[0])

    def test_dry_run_logs_nothing(self):
        page(self.root, "a/concepts/A.md", "x")
        brain.configure(self.root, dry_run=True)
        brain.log_usage("query", ["A"])
        run(brain.cmd_reindex)
        self.assertFalse(os.path.exists(os.path.join(self.root, "_brain", "metrics")))


    # ---- abstraction, dedupe, similar-not-exact
    def test_candidates_rank_existing_page_first(self):
        page(self.root, "chem/concepts/Fermentation.md", "Yeasts and bacteria eat sugars and make acids and gas.\n",
             {"type": "concept", "subject": "chem", "author": "owner", "gist": "microbes convert sugars"})
        page(self.root, "cook/concepts/Searing.md", "High heat browns the surface of meat.\n")
        page(self.root, "music/concepts/Counterpoint.md", "Independent melodic lines played together.\n")
        brain.configure(self.root)
        rows = brain.lookup_candidates("fermentation", gist="sugars turned into acid by yeast")
        self.assertEqual(rows[0][4].name, "Fermentation")
        self.assertGreater(rows[0][0], rows[1][0])
        rows = brain.lookup_candidates("Fermentaton")      # typo still matches by name
        self.assertEqual(rows[0][4].name, "Fermentation")

    def test_near_duplicate_lint(self):
        page(self.root, "chem/concepts/Maillard reaction.md", "Browning of sugars and amino acids under heat.\n")
        page(self.root, "cook/concepts/Maillard reactions.md", "Browning of sugars and amino acids under heat.\n")
        page(self.root, "music/concepts/Counterpoint.md", "Independent melodic lines played together.\n")
        brain.configure(self.root)
        pairs = {(a.name, b.name) for a, b, *_ in brain.near_duplicates()}
        self.assertEqual(len(pairs), 1)
        self.assertIn("Maillard reaction", next(iter(pairs)))
        page(self.root, "cook/concepts/Maillard reactions.md", "Same as [[Maillard reaction]].\n")
        brain.configure(self.root)
        self.assertEqual(brain.near_duplicates(), [])     # linked pairs are not flagged

    def test_pattern_instances_block(self):
        pat = page(self.root, "_brain/patterns/Slow transformation by microbes.md", "A culture slowly converts a substrate.\n",
                   {"type": "pattern", "subject": "global", "author": "assistant"})
        page(self.root, "chem/concepts/Fermentation.md", "x\n",
             {"type": "concept", "subject": "chem", "author": "owner",
              "instance-of": '"[[Slow transformation by microbes]]"'})
        page(self.root, "garden/concepts/Composting.md", "y\n",
             {"type": "concept", "subject": "garden", "author": "owner",
              "instance-of": '"[[Slow transformation by microbes]]"'})
        brain.configure(self.root)
        run(brain.cmd_reindex)
        text = readf(pat)
        block = text[text.index("<!-- instances:start -->"):text.index("<!-- instances:end -->")]
        self.assertIn("**chem**: [[Fermentation]]", block)
        self.assertIn("**garden**: [[Composting]]", block)
        self.assertIn("A culture slowly converts a substrate.", text)   # hand-written body intact
        before = snapshot(self.root)
        run(brain.cmd_reindex)
        self.assertEqual(before, snapshot(self.root))
        rows = brain.bridge_candidates()
        self.assertTrue(any({a.name, b.name} == {"Fermentation", "Composting"} and pt == 1
                            for a, b, sc, st, lx, pt, why in rows))
        self.assertIn("Slow transformation by microbes", readf(os.path.join(self.root, "_brain", "index.md")))

    def test_analogous_to_parsing_and_lint(self):
        page(self.root, "chem/concepts/Maillard reaction.md", "x\n")
        p = page(self.root, "cook/concepts/Caramelization.md", "Sugar browns.\n",
                 {"type": "concept", "subject": "cook", "author": "owner",
                  "analogous-to": '"[[Maillard reaction]]"'})
        brain.configure(self.root)
        pg = brain.Page(p)
        self.assertEqual(brain.fm_link_targets(pg, "analogous-to"), ["Maillard reaction"])
        self.assertIn("Maillard reaction", pg.links)          # counts as a real link
        self.assertIn("cook/concepts/Caramelization.md", run(brain.cmd_lint).split("analogous-to without")[1])
        page(self.root, "cook/concepts/Caramelization.md", "Sugar browns.\n- alike: heat\n- differs: no amino acids\n",
             {"type": "concept", "subject": "cook", "author": "owner", "analogous-to": '"[[Maillard reaction]]"'})
        brain.configure(self.root)
        self.assertNotIn("Caramelization", run(brain.cmd_lint).split("analogous-to without")[1])


    # ---- adopting an existing vault
    def test_survey_is_read_only_and_finds_the_mess(self):
        import shutil
        fixture = os.path.join(HERE, "..", "fixtures", "garden-notes")
        root = os.path.join(self.root, "garden-notes")
        shutil.copytree(fixture, root)
        before = snapshot(root)
        brain.configure(root)
        out = run(brain.cmd_survey)
        self.assertEqual(before, snapshot(root), "survey wrote something")
        self.assertIn("- tomato-blight/board.md", out.split("## Freeze candidates")[1])
        self.assertIn("## Missing link targets (5)", out)
        self.assertIn("[[Early blight]]", out)
        self.assertIn("Review - fungal diseases of tomato (copy).md", out.split("## Near-duplicates")[1])
        self.assertIn("- tomato-blight/Untitled.md", out.split("## Empty files")[1])
        self.assertIn("- private/", out.split("ignore filters")[1])
        self.assertIn("#tomatoes (1)", out)


    def use_example(self):
        """Copy the fictional demo vault into the temp dir and point the tool at it."""
        import shutil
        root = os.path.join(self.root, "demo")
        shutil.copytree(os.path.join(HERE, "..", "example"), root)
        brain.configure(root)
        return root

    # ---- interpolation feedback and board awareness
    def quiet(self, fn, *args, **kw):
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            fn(*args, **kw)
        return buf.getvalue()

    def test_bridge_accept_links_and_logs_scores(self):
        root = self.use_example()
        self.quiet(brain.cmd_bridge, "accept", "Vinaigrette", "Emulsions", "used-in", "mustard holds it")
        fm = brain.parse_frontmatter(brain.split_frontmatter(brain.read(os.path.join(root, "cooking/concepts/Vinaigrette.md")))[0])
        self.assertIn("[[Emulsions]]", fm.get("used-in", []))
        self.assertIn("[[Vinaigrette]] → `used-in` → [[Emulsions]]", brain.read(os.path.join(root, "_brain/bridges.md")))
        last = brain._read_jsonl("feedback.jsonl")[-1]
        self.assertEqual((last["decision"], last["suggested"], last["structure"]), ("accept", True, 1.0))

    def test_bridge_reject_is_never_suggested_again(self):
        self.use_example()
        pair = {"Sourdough project", "pH"}
        self.assertTrue(any({a.name, b.name} == pair for a, b, *_ in brain.bridge_candidates(top=50)))
        self.quiet(brain.cmd_bridge, "reject", "Sourdough project", "pH", "related", "")
        self.assertFalse(any({a.name, b.name} == pair for a, b, *_ in brain.bridge_candidates(top=50)))
        fb = brain.feedback_summary()  # 2 example lines + this one
        self.assertEqual((fb["reviewed"], fb["accepted"]), (3, 1))
        self.assertEqual(fb["by_signal"]["structure"], (1, 3))

    def test_idea_mark_sets_status(self):
        root = self.use_example()
        self.quiet(brain.cmd_idea, "Better weeknight steak", "promising")
        text = brain.read(os.path.join(root, "cooking/projects/Better weeknight steak.md"))
        self.assertIn("idea_status: promising", text)
        self.assertEqual(brain.feedback_summary()["ideas"], {"promising": 1})

    def test_board_is_read_only_and_matches_cards(self):
        root = self.use_example()
        board = os.path.join(root, "cooking/board.md")
        before = brain.read(board)
        out = self.quiet(brain.cmd_board, "Maillard reaction")
        self.assertIn("Sear test", out)
        self.assertNotIn("Season the", out)  # done cards are hidden
        self.assertEqual(brain.read(board), before)
        self.assertTrue(brain.is_protected(board))

    # ---- semantic re-rank
    def test_rerank_shortlist_format_and_cost_logged(self):
        self.use_example()
        out = self.quiet(brain.cmd_candidates_shortlist, "Pickling", "vegetables in salty brine")
        self.assertIn("same · narrower · broader · analogous · new", out)
        self.assertRegex(out, r"- \*\*Fermentation\*\* \(concept, chemistry\) — Microbes convert")
        last = brain._read_jsonl("usage.jsonl")[-1]
        self.assertEqual(last["operation"], "rerank")
        self.assertGreater(last["est_tokens_read"], 0)
        self.assertIn("1. ", self.quiet(brain.cmd_suggest_shortlist))

    def test_rerank_respects_config_toggle(self):
        self.use_example()
        brain.CFG["semantic_rerank"] = {"enabled": False}
        try:
            with self.assertRaises(SystemExit):
                self.quiet(brain.cmd_suggest_shortlist)
        finally:
            brain.CFG["semantic_rerank"] = {"enabled": True}

    def test_rerank_tags_feedback_and_hides_dropped(self):
        self.use_example()
        self.quiet(brain.cmd_rerank, "bridge", ["drop", "Sourdough project", "pH"])
        self.assertFalse(any({a.name, b.name} == {"Sourdough project", "pH"}
                             for a, b, *_ in brain.bridge_candidates(top=50)))
        self.quiet(brain.cmd_rerank, "bridge", ["keep", "Vinaigrette", "Emulsions"])
        self.quiet(brain.cmd_bridge, "accept", "Vinaigrette", "Emulsions", "used-in", "")
        self.assertTrue(brain._read_jsonl("feedback.jsonl")[-1]["reranked"])
        fb = brain.feedback_summary()
        self.assertEqual(fb["rerank_split"][True], (1, 1))
        self.assertEqual(fb["agent"], {"agent_rejected": 1, "agent_kept": 1})

    # ---- PDF highlights
    def test_highlights_read_from_pdf_annotations(self):
        import make_demo_pdf
        for objstm in (False, True):
            pdf = os.path.join(self.root, f"demo-{objstm}.pdf")
            with open(pdf, "wb") as fh:
                fh.write(make_demo_pdf.make_pdf(objstm=objstm))
            hls, _ = brain.read_highlights(pdf, with_text=False)
            self.assertEqual(len(hls), 9, f"objstm={objstm}")
            self.assertEqual([h["page"] for h in hls], [1] * 5 + [2] * 4)
            self.assertEqual({h["role"] for h in hls}, {"important"})  # no meanings until the owner sets them
            self.assertEqual(Counter(h["colour_name"] for h in hls),
                             Counter({"red": 3, "blue": 2, "purple": 2, "yellow": 2}))
            self.assertEqual([c for c, n, smp in brain.colours_to_ask(hls)], ["red", "blue", "purple", "yellow"])
            self.assertEqual(hls[1]["comment"], "Why seared food tastes savoury")
            self.assertEqual(hls[1]["author"], "demo")

    def test_highlight_text_when_ghostscript_present(self):
        import shutil as sh
        if not sh.which("gs"):
            self.skipTest("Ghostscript not installed")
        root = self.use_example()
        pdf = os.path.join(root, "chemistry", "sources", "Kitchen Chemistry Primer", "Kitchen Chemistry Primer.pdf")
        hls, note = brain.read_highlights(pdf)
        texts = [h["text"] for h in hls]
        self.assertIn("Maillard reaction", texts)
        self.assertIn("Mustard keeps a vinaigrette together because it coats the oil droplets.", texts)

    def test_highlights_write_is_idempotent_and_appends_only(self):
        root = self.use_example()
        pdf = os.path.join(root, "chemistry", "sources", "Kitchen Chemistry Primer", "Kitchen Chemistry Primer.pdf")
        note = os.path.join(os.path.dirname(pdf), "Kitchen Chemistry Primer.md")
        before = readf(note)
        run(brain.cmd_highlights, pdf, False, True)
        after = readf(note)
        self.assertIn(brain.HL_START, after)
        self.assertIn("[[Kitchen Chemistry Primer.pdf#page=2|p.2]]", after)
        head = before.split(brain.BL_START)[0].rstrip()
        self.assertTrue(after.startswith(head), "text above the block changed")
        run(brain.cmd_highlights, pdf, False, True)
        self.assertEqual(after, readf(note), "second --write changed the note")
        out = run(brain.cmd_reindex)
        self.assertIn("0 broken", out)
        im = brain.interest_map(brain.load()[0])
        by_name = {os.path.basename(p)[:-3]: v for p, v in im.items()}
        self.assertEqual(by_name["Kitchen Chemistry Primer"], 9)
        self.assertEqual(by_name["Maillard reaction"], 2)

    def test_colour_meanings_only_when_owner_sets_them(self):
        green = brain.hex_rgb("#7cc868")
        self.assertEqual(brain.classify_color(green), ("green", "important"))
        brain.HL_COLORS = [{"name": "green", "hex": "#7cc868", "role": "finding"}]
        try:
            self.assertEqual(brain.classify_color(green), ("green", "finding"))
            self.assertEqual(brain.classify_color(brain.hex_rgb("#ffd000"))[1], "important")
            hls = [{"colour_name": "green", "text": "a", "comment": ""},
                   {"colour_name": "yellow", "text": "b", "comment": ""}]
            self.assertEqual(brain.colours_to_ask(hls), [])  # only one colour left without a meaning
        finally:
            brain.HL_COLORS = []
        links = brain.pdfpp_links("> [[Primer.pdf#page=3&selection=1,2,3,4&color=red|Primer, p.3]] Dry surfaces brown faster")
        self.assertEqual((links[0]["page"], links[0]["role"]), (3, "important"))
        self.assertIn("Dry surfaces brown faster", links[0]["text"])


if __name__ == "__main__":
    unittest.main()
