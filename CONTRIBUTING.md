# Contributing

Thanks for helping Leon grow.

- **Keep `brain.py` stdlib-only.** No third-party dependencies.
- **Run the tests** before a PR: `python3 -m unittest discover -s tests -v`
- **Check the demo still lints clean:** `python3 _brain/tools/brain.py reindex --root example && python3 _brain/tools/brain.py lint --root example`
- **Behaviour changes go in `_brain/BRAIN.md`** (the schema agents follow), with a matching README update.
- **Safety rules are non-negotiable:** never write frozen files, never rewrite owner-authored text, never delete, keep `reindex` idempotent. Add a test for anything touching these.
- Never commit personal notes or vault data; examples must be fictional.
- Metrics must stay honest: estimates are labelled as estimates, real token counts stay null unless an agent reports them, and demo data carries `"example": true`.
