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
Clusters of one portfolio share a colour and are joined by a bold dotted line (nearest pair of buildings).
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
uv run python scripts/diff_snapshots.py data/snapshots/2026-12-09-baseline.json data/snapshots/NEW.json
```
Portfolios are matched by their buildings, because graph portfolio ids are reassigned when the graph is
rebuilt. The diff lists clusters that were added, removed, changed or renumbered, and rank
changes, including portfolios entering or leaving the top 10 and 20. Pass `--verified FILE` (a JSON
list of hand-checked clusters; see the script's docstring) to flag verified clusters whose buildings
changed. Record a hand-checked cluster (it copies the buildings, rank and score from a snapshot) with:

```bash
uv run python scripts/verify_cluster.py data/snapshots/2026-12-10-ranked.json --district 86 \
    --pid 2061-1 --reviewer "Name" --notes "what was checked"
```
Entries are stored in `data/verified_clusters.json`. Snapshots:
- `data/snapshots/2026-12-10-ranked.json`: baseline for the ranked map (use this one).
- `data/snapshots/2026-12-09-baseline.json`: older format, one set of clusters per 10/25/50% cut, from
  before ranking; `diff_snapshots.py` compares its 50% cut by default (`--old-cut`).

## Layout
- `scripts/map.py` – queries, clustering, HTML page
- `scripts/diff_snapshots.py` – compare two cluster snapshots; `scripts/verify_cluster.py` – record verified clusters
- `scripts/build_programs.py` – builds `data/programs/program_flags.json`
- `data/boundary/` – Assembly district boundaries; `data/fixtures/` – saved AD86 query results
- `artifacts/` – AEP list and district names
- `kickoff-prep.md` – briefing notes

## Known gaps
- 32 of 250 AEP addresses did not match a PLUTO address.
- ERP is broad (any work order in the window). Fixture mode lacks 7A data.
