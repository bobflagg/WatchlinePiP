# AD86 kickoff prep (meeting Wed Dec 9, 2026)

## The ask in brief

A map of Assembly District 86 showing clusters of badly maintained buildings from large portfolios, so Assemblymember Tapia's office can reach tenants and push HPD to prioritize them before HPD picks buildings for a 2027 Bronx Partners in Preservation (PIP) enforcement pilot. First version in early/mid January.

## What to say up front

- **It's feasible.** A first pass inside the real district finds qualifying clusters.
- **The 5-block cluster rule is what limits results.** With the strictest violation cut, 86 buildings in 54 portfolios qualify, but only 2 portfolios have 3 or more close together.
- **Under a strict ownership match, the top-10% cut leaves one cluster,** and it belongs to what looks like a nonprofit. The other top-10% cluster (`1167-1`) joins two owners only through a shared business address. Expect to relax the cut.
- **The program / rent-stabilization test filters little.** About 78% of pre-1974, 6+ unit lots are majority rent stabilized.
- **A working interactive map now exists** for all 65 Assembly districts: https://bobflagg.github.io/WatchlinePiP/ (code in the repo of the same name). Pick a borough, then a district, then how many ranked portfolios to show (top 10 / top 20 / all, default top 10); hover a portfolio in the legend to highlight its buildings.
- **"Top ten" is settled (Joel, after the kickoff):** ten was a loose cap to keep the output actionable, and "top" means violations per unit across each portfolio's surfaced buildings. The map now ranks portfolios with clusters by open Class C per unit, pooled over their cluster buildings (total violations / total units), with the mean of building rates shown alongside. Buildings must be in their district's top 50% to count; the 400 m rule stays.
- **Program lists are now in:** 7A, AEP, Emergency Repair (ERP) and HPD-financed housing count toward the program test, along with the earlier rent-stabilization and DOF exemption tests. The first-pass numbers below predate this.

## Current map results (AD86, provisional, don't circulate)

With the program lists added and buildings limited to the district's top 50%, AD86 has **24 portfolios with clusters (162 buildings); the top 10 cover 37 buildings and the top 20 cover 131.** Percentiles are computed within each district among 6+ unit buildings, so they mean different things in different districts.

AD86 top 10 by pooled open Class C per unit:

| Rank | Portfolio | Buildings | Units | Open Class C | Per unit (pooled) | Mean of buildings |
|---|---|---|---|---|---|---|
| 1 | `2963-1` | 3 | 162 | 611 | 3.77 | 3.85 |
| 2 | `10595-1` | 3 | 57 | 107 | 1.88 | 1.97 |
| 3 | `1167-1` | 5 | 216 | 361 | 1.67 | 1.78 |
| 4 | `1036-2` | 3 | 37 | 58 | 1.57 | 1.45 |
| 5 | `2678-1` | 3 | 128 | 153 | 1.20 | 1.20 |
| 6 | `8262-1` | 4 | 113 | 131 | 1.16 | 1.08 |
| 7 | `2061-1` | 4 | 139 | 143 | 1.03 | 1.20 |
| 8 | `12251-1` | 5 | 185 | 185 | 1.00 | 1.28 |
| 9 | `42805-1` | 4 | 107 | 106 | 0.99 | 0.99 |
| 10 | `125-1` | 3 | 56 | 53 | 0.95 | 0.93 |

Per-unit ranking favours small portfolios: the largest, `17792-1` (Heng Ly, 43 buildings), is #11 pooled and would be #9 on the mean. The #1 portfolio's corporate owner on HPD registrations is Neighborhood Restore, which is worth a look before anyone treats it as a bad actor.

The tables below are the earlier first pass, before the program lists, and are superseded for counts.

## First-pass results (earlier version)

**Assumptions:** the AD86 boundary (1,724 lots with 3+ residential units); results limited to 6+ units; Watchline portfolios; open Class C violations per unit; a cluster is 3+ buildings within 400 m of one of them; "program" means certain DOF exemptions, or built before 1974 with a majority of units stabilized in 2024.

| Violations-per-unit cut | Candidate buildings | Portfolios with a cluster | Of those, top ten by size |
|---|---|---|---|
| Top 10% | 86 | 2 | 1 |
| Top 25% | 230 | 8 | 2 |
| Top 50% | 469 | 22 | 6 |

Clusters at the top-25% cut:

| Owner or head officer on HPD registration, graph `portfolioId` | Examples | Size rank in AD86 | Note |
|---|---|---|---|
| Heng Ly (United Neighbors, HDFCs) `17792-1` | 2254 Grand Concourse, 2273 Tiebout | 1 | 19 buildings; looks like a nonprofit affordable operator. Also in top 10% |
| Consolato Cicciu (HDFCs) `16532-1` | 2270 Washington, 2247 Webster | 4 | Also HDFCs |
| Bramwell (Arista) and Lovett (MBD) `1167-1` | 1705 Andrews, 1805 University | 11 | Also in top 10%, but 2 buildings each, so neither owner has 3 |
| David Tennenbaum `2061-1` | 2390 Creston, 2300 Grand Concourse | 19 | Clear match |
| Leze Gazivoda `2678-1` | 2259 and 2320 Creston | 20 | Clear match |
| Ian Lagowitz `10595-1` | 2291 University, 41 W 184 | 21 | Clear match |
| Evelin Castillo `10754-1` | 2005 and 2027 Monterey | 29 | Same LLC |
| Timour Shafran, Ryan Zar (Point LLCs) `1036-2` | 2440 Walton, 2348 University | 69 | 2440 Walton is the subject of a 7A case in the news |

**Ownership evidence from the graph.** For each cluster I looked at the `Landlord` nodes that cover its buildings and the `CONNECTED_BY_*` edges between them (all flagged `inWatchline`).

| Portfolio | Landlord nodes covering the cluster | Links between them | Strength |
|---|---|---|---|
| `17792-1` | 1 (Heng Ly), all 19 buildings | none needed | Explicit |
| `2061-1` | 1 (Tennenbaum), all 3 | none needed | Explicit |
| `10595-1` | 1 (Lagowitz), all 3 | none needed | Explicit |
| `10754-1` | 1 (Castillo), all 3 | none needed | Explicit |
| `16532-1` | 2 (Cicciu, one spelled Consalato) | Same business address and Splink (weight 10) | Likely: a name typo and an identical address |
| `2678-1` | 2 (both Leze Gazivoda) | Splink only (weight 10); addresses differ by a typo (4419 vs 419 Third Ave) | Likely, but probabilistic |
| `1036-2` | 3 (two Shafran nodes, one Ryan Zar) | Shafran nodes: name and address; Zar to both: shared business address only (weight about 2) | Shafran explicit; Zar by address |
| `1167-1` | 2 (Bramwell, Lovett) | No direct edge; 2 hops via another Lovett node at the same Jamaica Ave address (address, then Splink) | Weakest: a shared address, no common name or LLC |

Portfolios are the graph's `portfolioId` values (the Postgres table matches them lot for lot). Anthony Gazivoda's portfolio `3353-1` is third largest in AD86 but has no 3-building cluster.

**2440 Walton is a useful example.** City Limits reported in July 2026 that tenants had filed for a 7A administrator there, in the context of Fix the City. The method surfaces it without being told.

## Questions to settle tomorrow

**Definitions**
1. ~~"Top ten portfolios": ranked by what, and counted in AD86 or citywide?~~ Settled: ranked within the district by open Class C per unit over each portfolio's surfaced buildings; ten is a loose cap.
2. "Multi-family": 3+ units or 6+?
3. "Highest per unit": what cutoff? In AD86 (3+ units) the median is 0.23 open C per unit and the 90th percentile is 1.55.
4. Should old violations count? About 21% of open Class C violations there were inspected before 2022. 1805 University has 79 open, only 1 inspected since Dec 2024; 1815 University has none since then. I'd suggest a recency window, or showing both numbers.
5. "5 block radius": around one building, or between every pair? How many metres?
6. "Explicit ownership match": is one landlord node (same head officer) enough on its own? What about the weaker links, such as a shared business address (`1167-1`, and the Zar link in `1036-2`) or a probabilistic Splink match (`2678-1`)?

**Purpose and scope**
7. What does Joel know about HPD's pilot criteria? What did the Assemblymember hear, and from whom? I found none published.
8. Should nonprofit and HDFC owners be in, flagged, or out? The largest portfolio in the district appears to be one.
9. Which criteria can be relaxed first? Suggest: violation cut, then radius, then top ten.
10. Who is the map for (office staff, organizers, public)? Static, interactive or hosted? Is a building list or tenant outreach sheet wanted too?
11. Which portfolio method: Who Owns What, Watchline, or both with differences shown?
12. Is anyone in the Bronx PIP group (Our Bronx, CASA, Mothers on the Move) involved?

**Working arrangement** (individual contributor)
13. Paid or volunteer, expected hours, and any agreement to sign?
14. Who owns the code and method, and can you write about or reuse it?
15. Who reviews, and who talks to the Assemblymember's office?

## Data status

| Need | Status |
|---|---|
| HPD violations | Loaded, inspections through Nov 26, 2026 |
| Registrations, deeds | Loaded, through Oct 30, 2026 |
| PLUTO | 26v3 |
| Rent stabilization | 2018–2024 unit counts from tax bills, not DHCR registrations |
| Affordability | DOF exemptions (Article XI, 420-c, Mitchell-Lama, NYCHA, UDAAP, HDFC) |
| 7A | In the database (`hpd_litigations`); only open (PENDING) cases count, 32 citywide |
| AEP | The AEP building list (250 buildings, addresses only), matched to PLUTO by address: 218 matched, 32 not (mostly spelling differences) |
| Emergency Repair (ERP) | HPD OMO and HWO charges from NYC Open Data (not in the database); counts any work order since 2024-12-09, which is about 18,000 buildings citywide, so it is broad |
| HPD-financed | HPD Affordable Housing Production by Building (NYC Open Data, `hg8x-zxpr`), about 6,400 BBLs |
| District boundaries | All 65 Assembly districts from City Planning in `data/boundary/all_ad.geojson`; names from `artifacts/assembly-district-names.json` |

AEP, ERP and financed data are loaded from files in `data/programs/` (rebuilt by `scripts/build_programs.py`), not from the database. Ask JustFix whether they already have these in their NYCDB, and whether ERP should be narrower.

## Background

- **PIP today** funds tenant organizing; the Bronx lead is Our Bronx with CASA and Mothers on the Move, in community districts 1–12. The page mentions no 2027 pilot or portfolio criteria. ([HPD](https://www.nyc.gov/site/hpd/services-and-information/partners-in-preservation.page))
- **Fix the City** coverage describes investigations of the most distressed portfolios, 7A administrators, penalties and possibly faster litigation, with no stated selection rule. ([City Limits, July 2026](https://citylimits.org/bronx-tenants-are-suing-to-get-their-landlords-out-under-mamdanis-fix-the-city-plan-more-could-get-the-boot/))
- **AD86** covers University Heights, Morris Heights, Mount Eden, Kingsbridge, Tremont and Fordham. ([NY Assembly](https://assembly.ny.gov/mem/Yudelka-Tapia/about/)) By lot count (3+ units) it is mostly Community District 5 (1,125), plus parts of 6 (290), 7 (224) and 4 (85).
- **Not read:** the Block by Block PDF (page 8) is too large for my fetch tool. [Skim it](https://www.nyc.gov/content/dam/nycgov/nyc-main/pdf/2026/block-by-block-report.pdf#page=8) before the call.

## Proposed plan to January

Done before the meeting: interactive map for all districts, per-district percentile cuts, and 7A, AEP, ERP and HPD-financed in the program test. Done after: portfolios ranked by open Class C per unit, with a top 10 / 20 / all selector.

1. **Week of Dec 14:** agree definitions (including how broad ERP should be); fix the 32 unmatched AEP addresses.
2. **Week of Dec 21:** hand-check ownership links in candidate clusters; add a building list or outreach sheet if wanted.
3. **Early January:** final interactive map with the evidence for each link and criterion; decide hosting (the repo is public for now) and whether to make it private.
