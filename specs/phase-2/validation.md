# Phase 2 validation

Phase 2 can merge when the following holds.

## Required
1. Queue: the AD86 list shows ranks 1 to 10, then 11 to 20, weaker ownership links first within each band, with the reason visible.
2. Status: every top-20 cluster shows unreviewed, verified or needs re-check; counts match `verified_clusters.json` matched by BBL set.
3. Diff surfacing: the app's re-check list equals the output of
   `uv run python scripts/diff_snapshots.py OLD.json NEW.json --district 86 --verified data/verified_clusters.json`
   for the same inputs.
4. First real use: `2061-1` is flagged needs re-check (2380 Creston added), re-verified by the user in the app, and the new entry matches what the CLI would write (compare on a scratch copy). Notes say what was not checked.
5. Undo still works and restores the file.
6. Gaps (32 of 250 AEP unmatched, broad ERP, tax-bill rent stabilization) appear beside affected items.

## Supporting checks
- `python3 -m unittest discover -s scripts -p 'test_*.py'` and `python3 -m unittest discover -s verify_app` pass.
- No changes to `docs/index.html` or committed baseline snapshots; `map.py` and `diff_snapshots.py` CLI output unchanged if refactored.
- No `.env` contents in logs, responses or commits.
- App still starts and lists clusters with no `.env` and no network.
