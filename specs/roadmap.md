# Roadmap: local verification app

**Goal:** a local web app that walks one reviewer through the `VERIFICATION.md` checklist for each
map cluster and records the result in `data/verified_clusters.json`. Clusters are algorithmic leads, not
determinations of ownership; the app helps turn a lead into something the office can rely on.

**Scope decisions**
- Single user, one machine, localhost only.
- Python stdlib server + vanilla JS (see `tech-stack.md`).
- Live read-only lookups (Postgres, Neo4j) from the start, alongside the ranked snapshot.
- Phases are milestones, not dates.

## Phase 1: MVP, AD86 end to end — COMPLETE
Outcome: verify one AD86 cluster from the list to a saved record.
- Load `data/snapshots/ad86.json`; list AD86's 22 ranked clusters (rank, score, buildings, units, open Class C).
- Cluster page with one section per `VERIFICATION.md` topic, per BBL:
  1. Building: address, units, year built (PLUTO), inside district.
  2. Violations: our open Class C count, rate vs district rate, score arithmetic for the weakest building, share inspected before 2022.
  3. Program basis: which test(s) apply; flag ERP-only buildings.
  4. Ownership: HPD head officer, corporate owner, business address; Landlord nodes and link strength.
  5. Spatial rule: each core building's distance to the anchor (400 m).
  6. Other flags (free text).
- Link-outs for independent checks: HPD Online, NYC Open Data `wvxf-dwi5`, ZoLa, Who Owns What, ACRIS.
- Per-item result (ok / differs / not checked) and notes; the notes field prompts for what was *not* checked.
- Save through `scripts/verify_cluster.py` so the record format is unchanged; remove an entry in error.
- Clear "unavailable" state when a database is unreachable (no crashes, no silent blanks).

**Status: complete** (merged in `4f17631`). **Done when:** one real AD86 cluster is verified in the app and the resulting `verified_clusters.json` entry matches what the CLI would write.

## Phase 2: Working the whole top 20 — COMPLETE
- Order the queue as VERIFICATION.md suggests: top 10 first, then ranks 11 to 20, weaker ownership links first.
- Show status per cluster: unreviewed, verified, needs re-check.
- Surface `diff_snapshots.py --verified` results: verified clusters whose buildings changed.
- Re-check `2061-1` (now #11, with 2380 Creston added) as the first real use.
- Show the known data gaps next to affected items (32 unmatched AEP addresses, broad ERP, rent-stab counts from tax bills).

## Phase 3: Pipeline-change workflow
- Pick old and new snapshots in the UI and show the diff (added, removed, changed, renumbered, rank moves).
- Match clusters by building sets, never by portfolio id.
- Export the review log (who checked what, what was not checked) for the office.

## Phase 4: Beyond AD86
- District picker for the other 64 districts, only when someone asks.
- Per-district rate shown prominently (the bar differs by district).

## Backlog and open questions
- Whether weaker ownership links count as a cluster; whether nonprofit or HDFC owners belong.
- Ranking by the weakest building ignores cluster size and tenants affected; the pooled rate is shown for comparison.
- Compare against the proposed three-building-core method once its scripts are back in the repo (not in `scripts/` currently).
- Optional ACRIS and Department of State lookups, if the sources allow scripted access.

## Non-goals
- Hosting, auth, multi-user concurrency.
- Changing `map.py`, the published `docs/index.html`, or baseline snapshots.
- Determining legal ownership.

## Risks
- Live databases make the app depend on credentials in `.env`; reviewer machines without them lose Phase 1 lookups.
- Our database is a snapshot (inspections through 2026-11-26); small drift from live open data is expected and should be labelled, not flagged as an error.
- Reusing `map.py` logic may need a small refactor to make it importable.
