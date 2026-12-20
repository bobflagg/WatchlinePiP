# Phase 2 plan: working the whole top 20

Decisions are in `requirements.md`.
Each group leaves a runnable app (`uv run python -m verify_app`).

## 1. Queue order
- `data.py`: order a district's clusters as VERIFICATION.md suggests: ranks 1 to 10 first, then 11 to 20, weaker ownership links first within each band.
- Weaker link = evidence tier (shared address only < Splink-only < same name+address < one Landlord node), derived from snapshot `nodes`; show the tier per cluster. Fall back to rank order if not derivable.
- Tests: ordering, ties, clusters with no link data.

## 2. Match verified records to current clusters
- Match each `data/verified_clusters.json` entry to a snapshot cluster by BBL set (Jaccard, as `diff_snapshots.py` does), never by portfolio id.
- Reuse `scripts/diff_snapshots.py` matching; make it importable with a minimal refactor, CLI output unchanged.
- Tests: renumbered pid, added building, removed building, no match.

## 3. Status per cluster
- Status: unreviewed, verified, needs re-check. Needs re-check only when the BBL set changed since the record; verified clusters keep their queue position.
- Show status in the list; filter by status; header counts (e.g. 7 of 20 verified).
- Tests: each status, and a record from another district is ignored.

## 4. Surface diff_snapshots --verified
- `/api/recheck` returns what `diff_snapshots.py --verified` prints for the district's records against the loaded snapshot (the check does not use an OLD snapshot), with the script's own lines.
- UI: re-check panel on the list page; banner on an affected cluster naming added and dropped BBLs.
- Tests: report text equals the script's output for the same records; route and cluster banner.

## 5. Re-check 2061-1
- Open 2061-1 (now #11, 2380 Creston added) and check that the app flags the new building and the old record.
- Re-verify it as the first real use; the reviewer types their own name.

## 6. Known gaps and wrap-up
- General gaps (32 of 250 AEP unmatched, broad ERP, no 7A in saved data, tax-bill rent stabilization) in a panel on the list page.
- Per cluster and per building, only where the data can say: ERP-only basis, rent-stabilization basis (tax-bill counts), rent-stabilized units above the PLUTO unit count. AEP and 7A gaps cannot be tied to a building and stay general notes.
- README section update; Phase 2 marked in `roadmap.md` (complete after the validation checks).
