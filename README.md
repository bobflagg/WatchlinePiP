# WatchlinePiP

A map of high-violation multi-family landlord portfolio clusters for each NYC Assembly district, using JustFix and Watchline data.

**Live map: https://bobflagg.github.io/WatchlinePiP/** (served from `docs/index.html`; it can take a few seconds to load).

**Problem statement (discussion draft): https://bobflagg.github.io/WatchlinePiP/problem.html** (served from `docs/problem.html`): what a good organizing lead is, the open decisions, and a worked example.

**How clusters are built:** [interactive explainer](https://claude.ai/artifact/4m69HUX4hGcJsxqPwwL242) (a public artifact; the generator `mkspec.py`, the spec and the built page are in `docs-src/`).

## What it shows
A building's score is its open HPD Class C violations per unit (buildings with 6+ units). A **cluster**
is an anchor building plus two other buildings of the same Watchline portfolio within 400 m of it,
all meeting a program test, chosen so that the weakest of the three scores as high as possible. The
cluster's score is that weakest building's rate, so it reads "at least 3 buildings here are each this
bad". Only clusters scoring above the district's overall rate (total open Class C / total units over
all its 6+ unit buildings) are kept, and they are ranked by score (ties: more open Class C). The map
shows the top 10, the top 20, or all of them.

Clusters take the best three first and remove them, so a portfolio can have several, marked (a), (b).
Clusters of one portfolio share a colour and are joined by a thin, faint dotted line (nearest pair of buildings).
Clicking a cluster in the list shows only its portfolio (all its clusters, including ones below Top N) and zooms to the cluster; clicking it again, Esc or the home button brings everything back.
Other buildings of the portfolio within 400 m of the anchor and above the district rate are shown
faded, joined by dashed lines, and do not change the score. The three core buildings are joined to the
anchor by thin solid lines. Legend and popups also show the pooled rate of the whole cluster.

Program test (any of):
- built before 1974 with more than half of units rent stabilized (2024)
- DOF exemption: Article XI, 420-c, Mitchell-Lama, NYCHA, UDAAP, HDFC
- open HPD 7A case
- on the HPD Alternative Enforcement Program (AEP) list
- HPD Emergency Repair Program (ERP) work order since 2024-12-09
- HPD-financed affordable housing

## Setup
Python 3.13 with [uv](https://docs.astral.sh/uv/):

```bash
uv sync
cp .env.example .env   # then fill in Neo4j (JustFix knowledge graph) and Postgres (Watchline) credentials
```

## Build the program flags
`data/programs/` holds HPD downloads aggregated by BBL (NYC Open Data: OMO charges `mdbu-nrqn`,
HWO charges `sbnd-xujn`, Affordable Housing Production by Building `hg8x-zxpr`). The AEP list is in
`artifacts/` (addresses only; matched to PLUTO). Rebuild the combined flags with:

```bash
uv run python scripts/build_programs.py [--erp-since 2024-12-09]
```

## Build the map
```bash
uv run python scripts/map.py --out output/ad_clusters.html                  # all 65 districts
uv run python scripts/map.py --districts 86 --out output/ad86.html          # one district
uv run python scripts/map.py --fixture data/fixtures/ad86_clusters.json --districts 86   # offline, AD86 only
```
To refresh the published map, build with `--out docs/index.html` and push.

The output is a single HTML file with the data embedded. It loads MapLibre GL from the jsDelivr CDN
and Esri light-gray basemap tiles, so it needs internet access when viewed but no other files.
Options: `--cut` (optional pre-filter by district percentile, default 0 = off), `--tops` (default `10,20,all`), `--default-top`,
`--radius`, `--min-cluster`, `--min-units`; see `--help`.

## Verifying results across pipeline changes
See [VERIFICATION.md](VERIFICATION.md) for the full checklist and handoff notes.

Save a snapshot of each run and diff it against the previous one:

```bash
uv run python scripts/map.py --snapshot data/snapshots/NEW.json --snapshot-label "pipeline v2" --out output/x.html
uv run python scripts/diff_snapshots.py data/snapshots/baseline.json data/snapshots/NEW.json
```
Portfolios are matched by their buildings, because graph portfolio ids are reassigned when the graph is
rebuilt. The diff lists clusters that were added, removed, changed or renumbered, and rank
changes, including portfolios entering or leaving the top 10 and 20. Pass `--verified FILE` (a JSON
list of hand-checked clusters; see the script's docstring) to flag verified clusters whose buildings
changed. Record a hand-checked cluster (it copies the buildings, rank and score from a snapshot) with:

```bash
uv run python scripts/verify_cluster.py data/snapshots/ad86.json --district 86 \
    --pid 2061-1 --reviewer "Name" --notes "what was checked"
```
Entries are stored in `data/verified_clusters.json`. Snapshots:
- `data/snapshots/baseline.json`: all 65 districts, ranked by weakest building (building cut top 50%).
  The frozen reference for diffs; replace it only deliberately, when the baseline itself should move.
- `data/snapshots/ad86.json`: AD86 only, same rule. The current snapshot the verification app reads;
  regenerate and overwrite it after a pipeline change (git keeps the history; diff against the committed
  copy with `git show REV:data/snapshots/ad86.json`).

## Reproduce the AD86 method comparison

The experimental comparison is separate from `map.py` and does not build or change the published map.
It compares the current rules with a three-building core: all pairs within 400 m, every core lot
strictly above the district-wide open Class C / apartment rate, ranked by the weakest core rate.
There is one entry per inferred portfolio. Ties favor more core apartments, smaller maximum pairwise
distance, then sorted BBLs. Nearby program-eligible lots are context only, including those below the
severity threshold. BBLs stand in for buildings; multi-building lots require review.

Replay the committed **complete** snapshot with Python's standard library (no credentials, databases,
or current program files required):

```bash
python3 scripts/compare_methods.py compare \
  --snapshot data/snapshots/2026-12-15-ad86-method-input.json \
  --out output/comparison
python3 -m unittest discover -s scripts -p 'test_compare_methods.py'
```

Outputs are `comparison.md` and `comparison.json`; the JSON includes all stages, ranks, membership
changes, core/context BBLs, and per-building evidence. The archived report is
`reports/2026-12-15-ad86-method-comparison.md`. Replay is deterministic, validates the snapshot's
SHA-256, and refuses the old partial `ad86_clusters.json` fixture (150 selected lots cannot supply
the full district denominator or every possible core).

The 2026-12-15 snapshot contains 1,202 lots, 48,136 apartments and 20,293 open Class C violations;
the district rate is 0.421576. Sequential stages yield:

| Rules | Portfolios | Scored BBLs |
|---|---:|---:|
| Current: top-half percentile, anchor neighborhoods, pooled portfolio rate | 24 | 162 |
| Replace percentile with above-district-rate threshold | 18 | 112 |
| Require membership in a pairwise-within-400-m triple, still pooling per portfolio | 17 | 105 |
| Select best three-building core, rank by weakest rate | 17 | 51 |
| Select best core with stronger recorded ownership connection (default) | 11 | 33 |

The ownership default requires a common landlord node or an exact normalized corporate-owner or
head-officer name across the three lots. This is automated record evidence, **not verified ownership**.
Weak or probabilistic links remain visible in the unfiltered `three_building_core` stage and frozen
graph edges. The ownership stage searches for an alternative qualifying core before dropping a
portfolio. Historical persistence and current-owner responsibility are not assessed in this stage.
Changes are attributed sequentially and depend on rule order; intermediate pooled stages are
diagnostics, not alternate definitions of the proposed three-building core.

To explore a stricter severity bar, use `--severity-multiplier 1.5` or `2` with a separate `--out`.
The comparison uses exact count/unit fractions for thresholds and core selection, not rounded rates.

To refresh inputs, capture once from the configured databases, then replay that new file:

```bash
uv run python scripts/compare_methods.py capture \
  --snapshot data/snapshots/NEW-ad86-method-input.json
python3 scripts/compare_methods.py compare \
  --snapshot data/snapshots/NEW-ad86-method-input.json --out output/comparison-new
```

Capture refuses to overwrite an existing snapshot and only reads the databases. It freezes all
district lots, program flags per lot, portfolio/landlord mappings, registration names, graph edges,
the boundary, source/query hashes, and capture metadata. No credentials are stored. Source freshness
differs by dataset; the maximum inspection date is not a status-refresh date. The sequential capture
is not an atomic transaction across databases, but both comparison methods replay exactly the same
frozen records. The current first-portfolio mapping behavior is inherited from `map.py`.

## Local frozen comparison map

Build a self-contained preview of all 24 current portfolios beside the 11 proposed leads:

```bash
python3 scripts/preview_comparison.py \
  --snapshot data/snapshots/2026-12-15-ad86-method-input.json \
  --out output/comparison/preview.html
python3 -m unittest discover -s scripts -p 'test_*.py'
```

Open `output/comparison/preview.html` in a browser. The maps move together; selecting a portfolio
compares current pooled scoring with its proposed core, or explains why it has no proposed lead.
Selected core buildings are amber, context buildings have faint teal circles and outer rings,
and context links are dashed. Expand the evidence sections for frozen HPD registrations, shared
landlord record IDs, direct graph links, and per-building program eligibility. Context is not scored
and its ownership is not verified by the core's evidence. All building data are embedded; only
MapLibre and Esri basemap tiles require internet. No database connection is used. The generator
refuses output under published `docs/` and does not modify `map.py` or the published map.

## Verify clusters locally
A small local web app walks a reviewer through the `VERIFICATION.md` checklist for one cluster and
records the result in `data/verified_clusters.json` through `scripts/verify_cluster.py`.

```bash
scripts/run_verify_app.sh        # starts the app, opens the browser, stops when you press Enter
uv run python -m verify_app      # or run it directly (http://127.0.0.1:8086)
```
Options: `--snapshot` (default `data/snapshots/ad86.json`), `--district` (86), `--port`, `--verified FILE`,
`--no-live`. The cluster list loads from the snapshot with no credentials or network. Live lookups
(Postgres, Neo4j, NYC Open Data) are read-only, read credentials from `.env` at run time, and show
"not available" when a source cannot be reached. The app binds to 127.0.0.1 only. Saving needs a
reviewer name and a statement of what was not checked; Remove undoes an entry. Tests:
`python3 -m unittest discover -s verify_app -t . -p 'test_*.py'`.

Working the top 20: the list is ordered as `VERIFICATION.md` suggests (ranks 1 to 10, then 11 to 20, then
the rest; weakest ownership link first within each, from the saved Landlord nodes and links, falling back to
rank if they are missing). Each cluster shows a status: unreviewed, verified, or needs re-check (a saved record
whose buildings no longer match the cluster; clusters are matched by their buildings, never by portfolio id).
A panel shows what `scripts/diff_snapshots.py --verified` reports for the loaded snapshot, and the Data gaps
column and notes mark where known gaps apply (ERP-only basis, tax-bill rent stabilization; the AEP and 7A gaps
are general notes).

## Layout
- `scripts/map.py` – queries, clustering, HTML page
- `scripts/diff_snapshots.py` – compare two cluster snapshots; `scripts/verify_cluster.py` – record verified clusters
- `verify_app/` – local verification web app; `scripts/run_verify_app.sh` – launcher
- `scripts/build_programs.py` – builds `data/programs/program_flags.json`
- `data/boundary/` – Assembly district boundaries; `data/fixtures/` – saved AD86 query results
- `artifacts/` – AEP list and district names

## Known gaps
- 32 of 250 AEP addresses did not match a PLUTO address.
- ERP is broad (any work order in the window). Fixture mode lacks 7A data.
