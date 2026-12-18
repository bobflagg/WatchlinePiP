# Phase 1 plan: MVP, AD86 end to end

Vertical slices: each group leaves a runnable app. Run with `uv run python -m verify_app`.

## 1. Server skeleton and snapshot list
- `verify_app/__main__.py`, `server.py`: `ThreadingHTTPServer` on `127.0.0.1`; reject non-local `Host`; saves POST-only.
- `data.py`: load `data/snapshots/2026-12-10-ranked.json`, district 86 (both configurable); district rate as exact count/unit fractions.
- Static `index.html`, `app.js`, `style.css`: ranked list (rank, score, buildings, units, open Class C).
- Works with no `.env` and no network.
- Tests: snapshot loading, district rate, list ordering.

## 2. Cluster page from local data
- Cluster route: one section per VERIFICATION.md topic (building, violations, program basis, ownership, spatial rule, other flags), per BBL.
- Violations: score arithmetic for the weakest building (open Class C / units) beside the district rate.
- Program basis from `data/programs/program_flags.json`; flag ERP-only buildings.
- Link-outs: HPD Online, NYC Open Data `wvxf-dwi5`, ZoLa, Who Owns What, ACRIS.
- Per-item ok / differs / not checked; explicit "could not confirm" for ownership; notes field prompting for what was not checked.
- Minimal `map.py` refactor so program test, rate and distance logic are importable; `map.py` output unchanged (verify by diff). State the refactor in the commit message.
- Tests: score arithmetic, ERP-only flagging.

## 3. Save and remove via verify_cluster.py
- Import `scripts/verify_cluster.py`; no second store. Reviewer name typed by the user, never defaulted. Notes require a "not checked" statement.
- Remove (undo) equivalent to its `--remove`.
- Tests: written entry equals what the CLI writes (run against a temp copy of `verified_clusters.json`); remove restores the file.

## 4. Live read-only lookups, fail soft
- `live.py`: Postgres (`JUSTFIX_DATABASE_URL`, fallback `POSTGRES_DSN`/`DATABASE_URL`) for PLUTO (address, units, year built), `hpd_violations`, `hpd_registrations`, `hpd_contacts`, `hpd_litigations`; confirm table/column names against `map.py` queries.
- Neo4j (`NEO4J_URI/USER/PASSWORD`) for portfolio membership and Landlord links; show link strength in evidence order.
- Each lookup returns data or an explicit unavailable reason; UI shows the reason. Read-only sessions, parameterized queries.
- Never print, log or send connection strings to the browser.
- Wire into sections: building facts, share inspected before 2022, HPD head officer/corporate owner/business address, distance to anchor (400 m).
- Label drift from the 2026-11-26 snapshot as normal, not an error.
- Tests: unavailable paths (no env, unreachable host) with stubs.

## 5. Docs and wrap-up
- Show known gaps next to affected items (32 of 250 AEP unmatched, broad ERP, rent stabilization not DHCR-based, fixture mode has no 7A).
- Update CLAUDE.md wording: snapshot list works offline, lookups degrade gracefully.
- Short README section on running the app.
- Verify one real AD86 cluster (see validation.md).
- Out of this phase: `diff_snapshots.py --verified` surfacing (Phase 2).
