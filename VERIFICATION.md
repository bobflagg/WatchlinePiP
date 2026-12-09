# Verifying the cluster results

Handoff notes for whoever checks the map's results. The map lists **clusters**: 3+ buildings of one
Watchline portfolio, within 400 m of an anchor building, that clear a violations-per-unit cut and meet a
program test. The groupings are algorithmic inferences, leads to verify, not determinations of
legal ownership. Verification is how a lead becomes something the office can rely on.

## Why this matters now
The portfolio pipeline (a separate project) is being tuned, so portfolios and clusters will change.
So verification has two parts: check a cluster by hand once, then use the snapshot tools to see
whether later pipeline runs change it.

## What you have
| Item | Where |
|---|---|
| Baseline snapshot of all 65 districts (1,101 clusters), taken before pipeline tuning | `data/snapshots/2026-12-09-baseline.json` |
| Verified-clusters record | `data/verified_clusters.json` |
| Record a verified cluster | `scripts/verify_cluster.py` |
| Compare two snapshots, re-check verified clusters | `scripts/diff_snapshots.py` |
| Live map | https://bobflagg.github.io/WatchlinePiP/ |

Setup (Python 3.13, `uv`, `.env` with Neo4j and Postgres credentials) is in `README.md`. A snapshot
or a clean diff needs the credentials only to *create* a new snapshot; diffing and recording need none.

## Priorities
AD86 is the district for the kickoff. Its baseline: 3 portfolios at the top-10% cut (19 buildings),
10 at top 25% (47), 24 at top 50% (162). Suggested order:
1. All 3 top-10% clusters in AD86, then the 10 top-25% clusters.
2. The weaker ownership links first (see "Ownership" below): `1167-1`, `1036-2`, `2678-1`, `16532-1`.
3. Other districts only when someone asks about them.

List a district's clusters from the snapshot:
```bash
python3 -c "import json;d=json.load(open('data/snapshots/2026-12-09-baseline.json'));\
[print(c,p,len(v['bbls'])) for c,g in d['districts']['86'].items() for p,v in g.items()]"
```

## Checklist for one cluster
For each building (BBL) in the cluster, using the snapshot for the BBL list:

**1. The building itself**
- Address, unit count and year built against PLUTO or ZoLa. Is it really 6+ residential units?
- Is it inside the district? (The map shows the boundary.)

**2. Violations**
- Open Class C count against [HPD Online](https://hpdonline.nyc.gov) or NYC Open Data
  (HPD Violations, `wvxf-dwi5`). Small differences are normal because our database is a snapshot
  (inspections through 2026-11-26); large ones need an explanation.
- The percentile claim: the building should be in the top N% of its district, among buildings with
  6+ units, by open Class C violations per unit. Cuts are per district, so a "top 25%" building in
  one district can have fewer violations than one in another.
- Are the violations recent? About 21% of open Class C violations in AD86 were inspected before 2022.

**3. Program basis** (the popup says which applies; any one is enough)
- Pre-1974 and more than half of units rent stabilized (2024 tax-bill counts, not DHCR registrations).
- DOF exemption (Article XI, 420-c, Mitchell-Lama, NYCHA, UDAAP, HDFC).
- Open (PENDING) HPD 7A case.
- On the HPD Alternative Enforcement Program list (`artifacts/`, addresses matched to PLUTO; 32 of 250 unmatched).
- HPD Emergency Repair (ERP) work order since 2024-12-09. This is broad, so check whether a building
  qualifies *only* through ERP; those are weakest.
- HPD-financed affordable housing (HPD Affordable Housing Production by Building).

**4. Ownership** (the most important check)
- HPD registration: head officer, corporate owner and business address for each building
  (HPD Online, or the `hpd_registrations` and `hpd_contacts` tables).
- Beyond HPD: ACRIS deeds and mortgages (do the LLCs share a signatory or lender?), NY Department of
  State entity filings, and Who Owns What (whoownswhat.justfix.org) as an independent portfolio view.
- Graph evidence: the cluster's popup shows the Landlord nodes and how they are linked. Strength, strongest first:
  one node covers all buildings; same name and address; probabilistic Splink match only; shared business address only.
  Treat the last two as needing a human decision. Say what you could and could not confirm.

**5. Spatial rule**
- Each building is within 400 m of an anchor building that has 2+ others of the portfolio within 400 m. This is
  not a pairwise rule, so members can be farther apart than 400 m; check distances to the anchor (the map's dashed
  lines show the connections). See `docs-src/cluster-explainer.html` for the full process.
- Note: a cluster is "3+ buildings that clear the cut together", so a looser-cut cluster can include
  buildings that are not in the stricter one.

**6. Anything else to flag**
- Nonprofit, HDFC or other mission-driven owners; the largest AD86 portfolio appears to be one.
- Active litigation, a pending 7A, or press coverage (for example 2440 Walton).

## Recording the result
```bash
uv run python scripts/verify_cluster.py data/snapshots/2026-12-09-baseline.json \
    --district 86 --cut 25 --pid 2061-1 --reviewer "Your name" --notes "what you checked and found"
```
This copies the cluster's buildings from the snapshot into `data/verified_clusters.json`, with your
name, date and notes. Verify at the cut you checked: the same portfolio can have different building
sets at 10, 25 and 50%, and each is a separate entry. Say in the notes what you did *not* check.
If the answer is "this is not a real cluster", put that in the notes too (or use `--remove` if the
entry was recorded in error) and tell the team so it can be fixed upstream.

Commit `data/verified_clusters.json` and push.

## After each pipeline change
```bash
uv run python scripts/map.py --snapshot data/snapshots/NEW.json --snapshot-label "pipeline vX" --out output/x.html
uv run python scripts/diff_snapshots.py data/snapshots/2026-12-09-baseline.json data/snapshots/NEW.json \
    --district 86 --verified data/verified_clusters.json
```
- The diff lists clusters added, removed, changed, or moved (a portfolio renumbered but with the same buildings).
- `--verified` flags every hand-checked cluster whose buildings changed; those need re-checking (the command
  exits with an error if any do).
- Review the differences, not the whole set. A change is not necessarily wrong; decide whether the new
  grouping is better and record why.

## Done so far
- Baseline snapshot of all districts.
- Cluster `2061-1` (David Tennenbaum, 2300 and 2295 Grand Concourse, 2390 Creston), AD86, top 25%: cross-checked
  on 2026-12-09 against PLUTO, HPD registrations, HPD violations and litigation. Everything consistent. That was
  an automated cross-check, **not human review**. Still to do for it: ACRIS and Department of State
  filings for the three LLCs, and the 2380 Creston link that appears only at the 50% cut.
- Findings from that check that apply to other clusters: the open-data violation counts can run a little
  ahead of our database; the rent-stabilized unit count can exceed the PLUTO unit count (21 of 20).

## Known gaps in the results
- 32 of 250 AEP addresses did not match a PLUTO address (mostly spelling differences).
- ERP counts any work order in the window (about 18,000 buildings citywide); it may be too broad.
- Fixture mode has no 7A data, and the fixture covers AD86 only.
- Rent stabilization uses tax-bill unit counts, not DHCR registrations.
- Several definitions are still open (see `kickoff-prep.md`): ranking of "top portfolios", whether weaker
  ownership links count, and whether nonprofit or HDFC owners belong.
