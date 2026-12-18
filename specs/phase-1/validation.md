# Phase 1 validation

Phase 1 can merge when the following holds.

## Required: a real AD86 cluster verified
1. Start the app: `uv run python -m verify_app`.
2. The reviewer picks one real AD86 cluster from the list (reviewer name and cluster chosen by the user) and works every checklist section in the app.
3. Save. The new entry in `data/verified_clusters.json` matches what the CLI would write for the same inputs:
   `uv run python scripts/verify_cluster.py data/snapshots/2026-12-10-ranked.json --district 86 --pid <pid> --reviewer "<name>" --notes "<notes>"`
   run against a scratch copy of the file, then compare the two entries field by field.
4. The notes in the saved entry say what was not checked.
5. Undo works: removing the entry restores the file to its prior content.

## Supporting checks (done as part of the build, not merge gates the user selected)
- `python3 -m unittest discover -s scripts -p 'test_*.py'` and the new app tests pass.
- `git diff` shows no changes to `docs/index.html` or committed baseline snapshots; `map.py` output unchanged if it was refactored.
- No `.env` contents appear in logs, responses or commits.

## Not required for this phase
- Offline/unavailable-state drill, formal guard-check pass, and `diff_snapshots` surfacing were not chosen as merge gates. They are still expected from the design (fail soft, localhost only) and will be exercised informally.
