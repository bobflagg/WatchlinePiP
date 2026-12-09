# WatchlinePiP

A map of high-violation multi-family landlord portfolio clusters for each NYC Assembly district, using JustFix and Watchline data.

**Live map: https://bobflagg.github.io/WatchlinePiP/** (served from `docs/index.html`; it can take a few seconds to load).

**How clusters are built:** [interactive explainer](https://claude.ai/artifact/4m69HUX4hGcJsxqPwwL242) (a private artifact: it opens only for people it has been shared with; the spec and built page are in `docs-src/`).

## What it shows
A building is flagged when it is in the top 10 / 25 / 50% of its Assembly district for open HPD
Class C violations per unit (buildings with 6+ units) **and** meets a program test. A cluster is
3+ flagged buildings of the same Watchline portfolio within 400 m of an anchor building (so members can be
more than 400 m apart).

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
Options: `--cuts`, `--default-cut`, `--radius`, `--min-cluster`, `--min-units`; see `--help`.

## Verifying results across pipeline changes
See [VERIFICATION.md](VERIFICATION.md) for the full checklist and handoff notes.

Save a snapshot of each run and diff it against the previous one:

```bash
uv run python scripts/map.py --snapshot data/snapshots/NEW.json --snapshot-label "pipeline v2" --out output/x.html
uv run python scripts/diff_snapshots.py data/snapshots/2026-12-09-baseline.json data/snapshots/NEW.json
```
The diff lists clusters that were added, removed, changed or moved (renumbered portfolios). Pass
`--verified FILE` (a JSON list of hand-checked clusters; see the script's docstring) to flag
verified clusters whose buildings changed. Record a hand-checked cluster (it copies the buildings from a
snapshot) with:

```bash
uv run python scripts/verify_cluster.py data/snapshots/2026-12-09-baseline.json --district 86 --cut 25 \
    --pid 2061-1 --reviewer "Name" --notes "what was checked"
```
Entries are stored in `data/verified_clusters.json` (empty until someone has verified a cluster). `data/snapshots/2026-12-09-baseline.json` is the baseline
before portfolio pipeline tuning.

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
