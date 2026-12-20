# Phase 2 requirements: working the whole top 20

## Goal
A reviewer can work AD86's top 20 clusters in order, see what is unreviewed, verified or stale,
and re-verify clusters whose buildings changed. Clusters stay algorithmic leads, not ownership determinations.

## In scope (from roadmap.md)
- Queue order: top 10, then ranks 11 to 20, weaker ownership links first.
- Status per cluster: unreviewed, verified, needs re-check.
- Surface `diff_snapshots.py --verified` results.
- Re-check `2061-1` (now #11, 2380 Creston added) as the first real use.
- Known data gaps next to affected items.

## Out of scope
- Snapshot picker and full diff UI, review-log export (Phase 3).
- Other districts (Phase 4).
- Changes to `map.py` output, `docs/index.html`, baseline snapshots. No bulk edits to `verified_clusters.json`.

## Decisions carried from Phase 1
- stdlib server, vanilla JS, localhost only; saves via `scripts/verify_cluster.py`; match by BBL sets; reviewer name typed by the user; notes say what was not checked.

## Context
- Phase 1 is merged (`4f17631`). `verified_clusters.json` already has uncommitted edits and there is an untracked `data/snapshots/2026-12-15-ad86-method-input.json`; neither is touched without direction.
- Verified records store `snapshot`, `rank`, `score`, `bbls`, so staleness can be computed without the graph.

## Decisions (answered)
1. Specs live in `specs/phase-2` (`specs/phase-1` stays the Phase 1 record).
2. "Weaker ownership link" = evidence-strength tiers from CLAUDE.md, weakest first: shared business address only, Splink-only, same name and address, one Landlord node covers all. Needs the snapshot `nodes` field to expose the tier; if not derivable offline, fall back to rank order and say so.
3. Top 20 is fixed: ranks 1 to 10, then 11 to 20 of `ad86.json`.
4. `diff_snapshots.py --verified` compares each record's buildings with the NEW snapshot only; the OLD snapshot is not used by that check (found in group 4). So no per-record old snapshot or `baseline.json` fallback is needed: the app compares records with the loaded snapshot. (Supersedes the earlier answer about each record's own snapshot and the baseline fallback.)
5. "Needs re-check" fires only when the building (BBL) set changes. Score and rank moves are shown, not status-changing.
6. Verified, unchanged clusters keep their queue position, marked verified.
7. Existing uncommitted changes (`verified_clusters.json`, `pyproject.toml`, `uv.lock`, `.env.example`, the 2026-12-15 snapshot) stay uncommitted; only Phase 2 work and specs are committed.
