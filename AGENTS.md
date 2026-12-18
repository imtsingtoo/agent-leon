# For AI agents working on this repository

- This repo is the **Leon** template. The schema agents follow inside a user's vault is `_brain/BRAIN.md`.
- To test changes: `python3 -m unittest discover -s tests -v`, then `python3 _brain/tools/brain.py reindex --root example` and `lint --root example` (expect 0 broken links; a second reindex must change nothing).
- Keep `_brain/tools/brain.py` stdlib-only. Never add personal data; the `example/` vault is fictional.
