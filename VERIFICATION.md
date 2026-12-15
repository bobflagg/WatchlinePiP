# Verifying the cluster results

Handoff notes for whoever checks the map's results. The map lists **clusters**: 3 buildings of one
Watchline portfolio, within 400 m of an anchor building, that meet a program test and are each above their
district's overall rate of open Class C violations per unit. A cluster is scored by its weakest building and
ranked by that score, and the map shows the top 10, 20 or all. The groupings are algorithmic inferences, leads to verify, not determinations of
legal ownership. Verification is how a lead becomes something the office can rely on.

## Why this matters now
The portfolio pipeline (a separate project) is being tuned, so portfolios and clusters will change.
So verification has two parts: check a cluster by hand once, then use the snapshot tools to see
whether later pipeline runs change it.

## What you have
| Item | Where |
|---|---|
| Baseline snapshot of all 65 districts with ranks (use this) | `data/snapshots/2026-12-10-ranked.json` |
| Older baseline, one set per 10/25/50% cut, before ranking | `data/snapshots/2026-12-09-baseline.json` |
| Verified-clusters record | `data/verified_clusters.json` |
| Record a verified cluster | `scripts/verify_cluster.py` |
| Compare two snapshots, re-check verified clusters | `scripts/diff_snapshots.py` |
| Live map | https://bobflagg.github.io/WatchlinePiP/ |

Setup (Python 3.13, `uv`, `.env` with Neo4j and Postgres credentials) is in `README.md`. A snapshot
or a clean diff needs the credentials only to *create* a new snapshot; diffing and recording need none.

## Priorities
AD86 is the district for the kickoff. It has 24 ranked portfolios (162 buildings); the top 10 cover
37 buildings and the top 20 cover 131. Suggested order:
1. The top 10 in AD86, in rank order, then ranks 11 to 20.
2. Within those, the weaker ownership links first (see "Ownership" below), such as `1167-1` (#3),
   `1036-2` (#4) and `2678-1` (#5).
3. Other districts only when someone asks about them.

List a district's ranked portfolios from the snapshot:
```bash
python3 -c "import json;d=json.load(open('data/snapshots/2026-12-10-ranked.json'))['districts']['86'];\
[print(v['rank'],p,len(v['bbls']),v['score']) for p,v in sorted(d.items(),key=lambda x:x[1]['rank'])]"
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
- The rate claim: each core building's open Class C / units should be above its district's overall rate
  (total open Class C / total units over all 6+ unit buildings in the district; shown in the map's subtitle).
  The rate is per district, so the bar differs between districts.
- The rank: the cluster's score is the lowest open Class C per unit among its 3 core buildings;
  check it against the buildings' counts, and that its rank is right relative to its neighbours.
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
- The 3 core buildings are each within 400 m of the anchor (solid lines on the map). This is
  not a pairwise rule, so core buildings can be farther apart than 400 m; check distances to the anchor. Faded
  buildings with dashed lines are extras within 400 m of the anchor and above the district rate; they do not change the score. See `docs-src/cluster-explainer.html` for the full process.
- Note: the cluster rule depends on the district rate and on which buildings pass the program test; the
  optional `--cut` pre-filter (default off) would also change which buildings form clusters.

**6. Anything else to flag**
- Nonprofit, HDFC or other mission-driven owners; the largest AD86 portfolio appears to be one.
- Active litigation, a pending 7A, or press coverage (for example 2440 Walton).

## Recording the result
```bash
uv run python scripts/verify_cluster.py data/snapshots/2026-12-10-ranked.json \
    --district 86 --pid 2061-1 --reviewer "Your name" --notes "what you checked and found"
```
This copies the cluster's buildings, rank and score from the snapshot into `data/verified_clusters.json`,
with your name, date and notes. Re-recording replaces any entry in the district that shares a building
with the cluster. Say in the notes what you did *not* check.
If the answer is "this is not a real cluster", put that in the notes too (or use `--remove` if the
entry was recorded in error) and tell the team so it can be fixed upstream.

Commit `data/verified_clusters.json` and push.

## After each pipeline change
```bash
uv run python scripts/map.py --snapshot data/snapshots/NEW.json --snapshot-label "pipeline vX" --out output/x.html
uv run python scripts/diff_snapshots.py data/snapshots/2026-12-10-ranked.json data/snapshots/NEW.json \
    --district 86 --verified data/verified_clusters.json
```
- Portfolios and verified clusters are matched by their buildings, not by id: ids are reassigned when the
  graph is rebuilt. `10595-1 -> 10594-1` means the same cluster under a new id.
- The diff lists clusters added, removed, changed or renumbered, and rank changes (`RANK 2061-1: #7 -> #12 (left top 10)`).
- `--verified` flags every hand-checked cluster whose buildings changed, with its current rank; those need
  re-checking (the command exits with an error if any do). A rank change alone is not flagged: the
  cluster is still the same buildings, it just moved in the list.
- Review the differences, not the whole set. A change is not necessarily wrong; decide whether the new
  grouping is better and record why.

## Done so far
- Baseline snapshot of all districts.
- Cluster `2061-1` (David Tennenbaum, 2300 and 2295 Grand Concourse, 2390 Creston), AD86, at the old top-25%
  cut: cross-checked on 2026-12-09 against PLUTO, HPD registrations, HPD violations and litigation. Everything
  consistent. That was an automated cross-check, **not human review**. Under the ranked map (top-50% building
  cut) the cluster is #7 in AD86 and has a fourth building, 2380 Creston, so the diff flags it for
  re-checking. Still to do: 2380 Creston, then ACRIS and Department of State filings for the LLCs.
- Findings from that check that apply to other clusters: the open-data violation counts can run a little
  ahead of our database; the rent-stabilized unit count can exceed the PLUTO unit count (21 of 20).

## Known gaps in the results
- 32 of 250 AEP addresses did not match a PLUTO address (mostly spelling differences).
- ERP counts any work order in the window (about 18,000 buildings citywide); it may be too broad.
- Fixture mode has no 7A data, and the fixture covers AD86 only.
- Rent stabilization uses tax-bill unit counts, not DHCR registrations.
- Several definitions are still open (see `kickoff-prep.md`): whether weaker ownership links count, and
  whether nonprofit or HDFC owners belong. "Top portfolios" is settled (ranked by open Class C per unit).
- Ranking by per-unit rate favours small portfolios with a few very bad buildings over large ones. In AD86
  the largest, `17792-1` (43 buildings), ranks #11 pooled; it would rank higher on the mean of building rates.
