# Phase 1 requirements: MVP, AD86 end to end

Clusters are algorithmic leads, not determinations of legal ownership. UI text and docs must not say otherwise.

## Scope
In:
- List AD86's 24 ranked clusters from `data/snapshots/2026-12-10-ranked.json`.
- Cluster page with the six VERIFICATION.md topics, per BBL, our data beside the public source, with link-outs.
- Per-item ok / differs / not checked, notes, save and remove through `scripts/verify_cluster.py`.
- Live read-only Postgres and Neo4j lookups from the start, failing soft.

Out (later phases or non-goals):
- `diff_snapshots.py --verified` re-check surfacing (Phase 2).
- Status per cluster, queue ordering across the top 20, snapshot picker, export (Phases 2 and 3).
- Other districts (Phase 4); hosting, auth, multi-user.
- Changes to `docs/index.html`, baseline snapshots, or `map.py` output.

## Decisions
- Python 3.13 stdlib `ThreadingHTTPServer` on `127.0.0.1`, vanilla JS, no new dependencies (see `tech-stack.md`).
- Live lookups are in Phase 1; the snapshot list must still load with no credentials or network.
- A minimal refactor of `map.py` is allowed to make program test, rate and distance logic importable. Its output must stay unchanged, and the change must be stated in the commit.
- CLAUDE.md wording is updated to: snapshot list works offline, lookups degrade gracefully.
- Reviewer name is entered by the user. Notes must say what was not checked.
- Rates compared as exact count/unit fractions; rounded only for display.
- Clusters matched by BBL set, never by portfolio id alone.

## Domain rules
- Building score = open HPD Class C per unit (6+ unit buildings). Cluster score = weakest building. District rate = total open Class C / total units over all 6+ unit buildings in the district.
- Spatial rule: each core building within 400 m of the anchor (not pairwise).
- Program test (any one): pre-1974 and >50% rent stabilized; DOF exemption; open 7A; AEP; ERP since 2024-12-09 (flag ERP-only as weakest); HPD-financed.
- Ownership evidence order: one Landlord node; same name and address; Splink-only; shared business address only. The last two need a human decision; "could not confirm" is an explicit, easy answer.

## Context
- Snapshot shape: `districts[ad][pid] = {rank, score, score_mean, bbls, units, open_c, nodes}`.
- Database is a snapshot (inspections through 2026-11-26); small drift from live open data is normal and labelled, large drift needs an explanation.
- Credentials: Neo4j `NEO4J_URI/USER/PASSWORD`; Postgres `JUSTFIX_DATABASE_URL`, falling back to `POSTGRES_DSN`/`DATABASE_URL`. `.env` is never read by Claude, printed, or sent to the browser.
- Known gaps shown, not hidden: 32 of 250 AEP addresses unmatched; ERP is broad; fixture mode has no 7A; rent stabilization is from tax bills, not DHCR.
- `compare_methods.py` and `preview_comparison.py` are absent; do not depend on them.
- Open item: confirm Postgres table and column names for PLUTO units and year built against `map.py`.
