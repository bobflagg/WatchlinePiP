"""Generate docs-src/cluster-explainer-spec.json for the pipeline-explainer skill.

  python3 docs-src/mkspec.py
  python3 ~/code/WatchlineQA/.claude/skills/pipeline-explainer/scripts/build.py \
      docs-src/cluster-explainer-spec.json docs-src/cluster-explainer.html --local output/explainer-preview.html

Numbers are from an AD86 run on 2026-12-15 (HPD inspections through 2026-11-26). Code snippets are pinned
to SHA below, which must be a pushed commit; re-check every snippet's start text after changing map.py.
"""
import json
from pathlib import Path

SHA = "8e47871"
S = {}
S["title"] = "Cluster building process"
S["eyebrow"] = "Working map · WatchlinePiP"
S["heading"] = "How a building ends up on the map"
S["intro"] = ("The map shows clusters: three buildings of one Watchline portfolio that sit close together, each with a high rate of "
  "open Class C violations per unit and a program basis. A cluster is scored by its weakest building, so it reads: at least three buildings here "
  "are each this bad. Clusters above the district's overall rate are ranked by that score, and the map shows the top 10, the top 20 or all. "
  "Click a box on either view to see what the code does, the numbers for AD86 and the pinned code. "
  "The ownership grouping comes from a separate pipeline that is being tuned, so the weakest evidence is at stage 7. "
  "Numbers are from a run on 2026-12-15 (HPD inspections through 2026-11-26).")
S["repos"] = {"ad86": {"path": "~/code/AD86", "sha": SHA, "slug": "bobflagg/WatchlinePiP", "label": "WatchlinePiP"}}


def v(id, label, layout, title, desc, **kw):
    d = dict(id=id, label=label, layout=layout, title=title, desc=desc); d.update(kw); return d


pipe_items = [
 {"id": "s1", "kind": "det", "title": "1 · Buildings in the district", "sub": "6+ residential units, from PLUTO"},
 {"id": "s2", "kind": "det", "title": "2 · Violations per unit", "sub": "building score and district rate", "label_before": "all buildings"},
 {"id": "s3", "kind": "warn", "title": "3 · Program test", "sub": "any of six program reasons", "label_before": "scored"},
 {"id": "s4", "kind": "ml", "title": "4 · Watchline portfolio", "sub": "graph portfolioId for each building", "label_before": "pass the test"},
 {"id": "s5", "kind": "det", "title": "5 · Cluster rule", "sub": "best 3 within 400 m of an anchor", "label_before": "in a portfolio"},
 {"id": "s6", "kind": "det", "title": "6 · Rank clusters", "sub": "by the weakest building's rate", "label_before": "clusters"},
 {"id": "s7", "kind": "warn", "title": "7 · Ownership evidence", "sub": "how the landlord nodes are linked", "label_before": "ranked clusters"},
 {"id": "s8", "kind": "rem", "title": "8 · Map and snapshot", "sub": "top 10 / 20 / all; JSON record", "label_before": "ranked + evidence"},
]
side = [
 {"id": "files", "kind": "io", "title": ["Program lists", "(files, 7A)"], "x": 524, "w": 148, "span": ["s2", "s3"], "marks": [{"text": "AEP, ERP, financed", "to": "s3"}]},
 {"id": "graph", "kind": "io", "title": ["JustFix", "knowledge graph"], "x": 524, "w": 148, "span": ["s4", "s7"], "marks": [{"text": "portfolioId", "to": "s4"}, {"text": "landlord links", "to": "s7"}]},
]
views = [
 v("pipe", "Pipeline", "flow", "Cluster building pipeline", "Eight stages from district buildings to a published map.", x=190, w=300, items=pipe_items, side=side),
]
# decision view: one building
qs = [("q1", "6+ residential units?", "PLUTO unitsres", "o1", "Not considered", "building left out"),
      ("q2", "Above the district rate?", "open Class C per unit", "o2", "At or below the rate", "building left out"),
      ("q3", "Meets a program test?", "any one of six", "o3", "No program basis", "building left out"),
      ("q4", "In a Watchline portfolio?", "graph lookup", "o4", "No portfolio", "building left out"),
      ("q5", "In a cluster of its portfolio?", "best 3 near an anchor, or a nearby extra", "o5", "Not in a cluster", "building left out"),
      ("q6", "Cluster ranked in the top N?", "N = 10 or 20 on the page", "o6", "Shown only under All", "or a larger N")]
nodes_m, edges = [], []
y = 24
for i, (q, t, sub, o, ot, osub) in enumerate(qs):
    nodes_m.append({"id": q, "kind": "det", "x": 40, "y": y, "w": 300, "h": 50, "title": t, "sub": sub})
    nodes_m.append({"id": o, "kind": "io", "x": 420, "y": y, "w": 220, "h": 50, "title": ot, "sub": osub})
    edges.append({"from": q, "to": o, "label": "no"})
    if i < len(qs) - 1:
        edges.append({"from": q, "to": qs[i + 1][0], "label": "yes"})
    y += 76
nodes_m.append({"id": "dres", "kind": "rem", "x": 40, "y": y, "w": 300, "h": 50, "title": "Shown on the map", "sub": "dot, solid or dashed lines, rank, badge"})
edges.append({"from": "q6", "to": "dres", "label": "yes"})
views.append(v("decide", "One building", "manual", "Decision for one building",
               "Six yes/no tests a building must pass to appear on the map.", width=680, height=y + 74, nodes=nodes_m, edges=edges))
S["views"] = views

N = {}


def node(id, kind, title, ref, lede, what, nums=None, measured=None, open=None, code=None, widget=None, tag=None):
    d = dict(kind=kind, title=title, ref=ref, lede=lede, what=what)
    for k, val in (("nums", nums), ("measured", measured), ("open", open), ("code", code), ("widget", widget), ("tag", tag)):
        if val:
            d[k] = val
    N[id] = d


node("s1", "det", "1 · Buildings in the district", "scripts/map.py · SQL_LOTS",
 "For each Assembly district, take every tax lot with 6 or more residential units that lies inside the district boundary.",
 ["Source is PLUTO (`pluto_latest`); the unit count is `unitsres`.",
  "A lot is inside the district if its latitude and longitude point falls inside the boundary polygon (City Planning file, `data/boundary/all_ad.geojson`).",
  "Lots on a district border are placed by that point only; the borough is the one with the most lots in the district."],
 nums=[["1,202", "buildings with 6+ units in AD86"]],
 open=["The threshold is 6 units, not the 3+ units the office may have in mind; it is a parameter (`--min-units`). Whether \"multi-family\" means 3+ or 6+ is an open question."],
 code=["sql_area"])
node("s2", "det", "2 · Violations per unit", "scripts/map.py · SQL_LOTS, fetch",
 "Count each building's open Class C HPD violations and divide by its units: that rate is the building's score. The district's overall rate is the bar a cluster must clear.",
 ["Open Class C = `hpd_violations` rows with class C and status Open; inspection date is not used to exclude any.",
  "The district rate is total open Class C divided by total units over all 6+ unit buildings in the district, before the program test.",
  "No percentile cut is applied by default (`--cut` is an optional pre-filter, 0 = off). The percentile is still stored but does not decide anything.",
  "The bar is per district, so the same score means a different distance above the norm in different districts."],
 nums=[["0.42", "AD86 district rate: 20,293 open Class C on 48,136 units"], ["442", "program-test buildings above that rate"]],
 open=["About 21% of open Class C violations in AD86 were inspected before 2022. Old and recent violations count equally.",
       "The popup shows the count since 2024-12-01, but the score uses all open violations.",
       "A district-wide rate is a low bar: it counts every building, including the many with no open violations."],
 code=["sql_viol", "rate_fn"])
node("s3", "warn", "3 · Program test", "scripts/map.py · SQL_LOTS, fetch",
 "A building stays only if there is a reason to think it is in an affordability or enforcement program. Any one of six reasons is enough.",
 ["Built before 1974 and more than half of units rent stabilized (2024 tax-bill counts).",
  "A DOF exemption: Article XI, 420-c, Mitchell-Lama, NYCHA, UDAAP or HDFC (latest exemption year).",
  "An open (PENDING) HPD 7A case.",
  "On the HPD Alternative Enforcement Program list (an address list matched to PLUTO).",
  "An HPD emergency repair (ERP) work order created since 2024-12-09 (OMO or HWO charges, not demolition).",
  "In HPD's Affordable Housing Production by Building (any start date).",
  "The last three come from `data/programs/program_flags.json`, built by `scripts/build_programs.py`."],
 nums=[["1,065 of 1,202", "buildings in AD86 that pass"], ["794 / 188 / 2 / 17 / 571 / 214", "pass by rent stab. / exemption / 7A / AEP / ERP / financed (overlapping)"], ["84", "pass only through ERP"]],
 open=["ERP is broad: about 18,000 buildings citywide have a work order in the window. 84 of the 1,065 qualify only through it; treat them as the weakest program evidence. One example is 2201 Davidson Avenue, which is in cluster 2963-1.",
       "32 of 250 AEP addresses did not match a PLUTO address.",
       "Rent stabilization uses tax-bill unit counts, not DHCR registrations; 2390 Creston shows 21 stabilized units of 20."],
 code=["sql_rs", "prog_flag"], tag="Broadest test")
node("s4", "ml", "4 · Watchline portfolio", "scripts/map.py · Q['lot_graph']",
 "Each surviving building is looked up in the JustFix knowledge graph to get its Watchline `portfolioId`. Buildings with no portfolio are dropped.",
 ["Cypher: `Lot` to `Portfolio` via `IN_PORTFOLIO`; the first `portfolioId` is used.",
  "The covering `Landlord` nodes are fetched in the same query for stage 7.",
  "The portfolio itself is produced upstream: Landlord nodes are linked by name, address, company, deed, curation or a probabilistic Splink match, and portfolios are the connected groups. That pipeline is not in this repo and is being tuned."],
 nums=[["1,052 of 1,065", "program-test buildings in AD86 that are in a portfolio"], ["134", "lots citywide in portfolio 17790-1"]],
 open=["Everything downstream depends on this assignment. When the portfolio pipeline changes, clusters and ranks change; that is why snapshots and the diff script exist."],
 code=["cypher_lot"])
node("s5", "det", "5 · Cluster rule", "scripts/map.py · find_clusters",
 "Within each portfolio, a cluster is an anchor building plus the two others within 400 m of it that make the weakest of the three as strong as possible. That weakest rate is the cluster's score.",
 ["Every building in the portfolio is tried as the anchor; its 400 m neighbours are sorted by their own rate and the top two join it. The anchor whose weakest member scores highest wins.",
  "The best cluster is taken, its buildings are removed, and the search repeats, so one portfolio can have several clusters, marked (a), (b). On the map they share one colour and are joined by a thin dotted line.",
  "Other buildings of the portfolio within 400 m of the anchor and above the district rate become nearby extras. If one is in range of the anchors of several clusters of the portfolio, it goes to the nearest. Extras are shown but do not change the score.",
  "A cluster is kept only if its score is above the district rate. Distance is great-circle (haversine) between lot points, in metres."],
 nums=[["22 · 18", "clusters · portfolios in AD86"], ["66 + 39", "core buildings + nearby extras (105 in all)"]],
 open=["400 m is an assumption for the \"5-block radius\"; it is a parameter (`--radius`). The test is distance to the anchor, not between every pair, so two core buildings can be up to 800 m apart.",
       "With a minimum score the size has to be fixed at 3 (`--min-cluster`): adding a building can never raise the minimum.",
       "The score ignores size: a cluster of three 8-unit buildings can outscore one with hundreds of tenants."],
 code=["find_core", "find_extra", "assign_extra", "dist_m"], widget="worked")
node("s6", "det", "6 · Rank clusters", "scripts/map.py · rank_portfolios",
 "Clusters are ranked within the district by their score, the weakest core building's open Class C per unit. The page shows the top 10, the top 20 or all of them.",
 ["Score = the lowest rate among the 3 core buildings, so it reads: at least 3 buildings here are each this bad.",
  "The pooled rate of the whole cluster (total open Class C ÷ total units, extras included) is computed too and shown in the legend and popup, but does not set the rank.",
  "Ties go to more open Class C, then the cluster name.",
  "This follows JustFix's reading of \"top ten\": ten is a loose cap on a ranked list."],
 nums=[["22", "ranked clusters in AD86"], ["53 · 99 · 105", "buildings shown at top 10 · top 20 · all"], ["2.50", "score of #1, 17790-1 (a)"], ["0.88", "score of #10, 2678-1"]],
 open=["Ranking by the weakest building ignores how many tenants are affected. 2963-1 (#2) has a pooled rate of 3.77 but is scored 2.36, its weakest building.",
       "The score is provisional; the pooled rate is shown so the choice can be revisited.",
       "43 of 65 districts have fewer than 10 clusters, so top 10, top 20 and all show the same map there."],
 code=["rank_fn"], widget="ranking")
node("s7", "warn", "7 · Ownership evidence", "scripts/map.py · evidence",
 "For each ranked cluster, the code looks at the Landlord nodes covering its buildings and the Watchline links between them, and labels how strongly the buildings are tied to one owner.",
 ["One node covers every building: strongest.",
  "Several nodes with direct links: shown with the link types (NAME, DEED, CURATION, SPLINK, COMPANY, ADDRESS). A note appears when only address, company or Splink links join them.",
  "Several nodes with no direct link: the shortest path (up to 6 hops) is shown, or \"no path\".",
  "A shared address or a probabilistic match is a hint, not proof, and absence of a link does not show the owners differ."],
 nums=[["1 node", "covers all 3 buildings of 2963-1 (#2)"], ["2 nodes", "cover 17790-1 (a) (#1), directly linked by ADDRESS only"]],
 measured=["Three buildings of portfolio 2061-1 were cross-checked against HPD registrations on 2026-12-09, under an earlier rule: all list David Tennenbaum as head officer, each through its own LLC. That was an automated check, not a human review, and it has not been repeated for the current clusters."],
 open=["This is the weakest stage: it inherits every assumption of the portfolio pipeline, and the label describes graph links, not legal ownership.",
       "The rank does not consider evidence strength: a cluster joined only by a shared address can rank #1.",
       "The top cluster's head officers (Heng Ly and another) may be a mission-driven or HDFC operator; check before treating it as a bad actor. 2963-1's corporate owner on HPD registrations is Neighborhood Restore.",
       "Not yet checked for any cluster: ACRIS deeds, Department of State filings, Who Owns What."],
 code=["ev_single", "ev_weak"])
node("s8", "rem", "8 · Map and snapshot", "scripts/map.py · build, render, snapshot",
 "The results are written to a standalone HTML map and, on request, to a JSON snapshot so later runs can be compared.",
 ["The page embeds each district's boundary, buildings, lines, ranks and evidence; the Top 10 / Top 20 / All buttons filter by rank.",
  "Clusters of one portfolio take the same colour, and a thin dotted line (1.5 px, 70% opacity, on a faint white halo) joins each to the nearest of the others (shortest links first, so no loops). The list says \"Same portfolio as #3, #6\". The link shows only when both clusters are within Top N.",
  "Clicking a cluster in the list isolates its portfolio: only that portfolio's clusters stay on the map, including any below the Top N cut-off (the list marks them), and the map zooms to the clicked cluster. Clicking it again, Esc or the home button restores everything; changing Top N or district also does. Hovering only dims the rest.",
  "Thin solid lines join each cluster's anchor to its other two core buildings; nearby extras are faded and joined by dashed lines (a minimum spanning tree).",
  "`--snapshot` records, for every district, each ranked cluster's rank, score, pooled score, core and all building BBLs, units, open Class C count and landlord node ids.",
  "`scripts/diff_snapshots.py` lists clusters added, removed, changed or moved between two snapshots and rank changes; hand-verified clusters are flagged if their buildings change."],
 nums=[["612", "clusters in the 2026-12-15 build, all 65 districts"]],
 open=["The committed baseline snapshots (2026-12-09 and 2026-12-10) use the earlier percentile rule, so a diff against them mostly shows the rule change. See VERIFICATION.md for how to check a cluster."],
 code=["core_lines", "link_lines", "topn_js", "snapshot_fn"])
node("files", "io", "Program lists (files, 7A)", "scripts/build_programs.py",
 "AEP, ERP and HPD-financed lists, aggregated by BBL into one JSON file; 7A is read from the database.",
 ["AEP: a provided address list, matched to PLUTO by address.", "ERP: HPD OMO and HWO charges since a cutoff date.", "Financed: HPD Affordable Housing Production by Building.", "7A: `hpd_litigations`, case type 7A, status PENDING."],
 code=["build_flags"])
node("graph", "io", "JustFix knowledge graph", "Neo4j (`justfix`)",
 "Source of portfolios and landlord links. Read-only from this project.",
 ["`Lot`, `Landlord` and `Portfolio` nodes; `CONNECTED_BY_*` edges between Landlord nodes (all edge types count)."])
outs = {"o1": ("Not considered", "Fewer than 6 residential units, or no coordinates. It is never ranked."),
        "o2": ("At or below the rate", "Open Class C per unit is not above the district's overall rate, so the building can be neither a core building nor a nearby extra."),
        "o3": ("No program basis", "None of the six program reasons apply, so it is dropped even if its violation rate is high."),
        "o4": ("No portfolio", "No Watchline portfolio in the graph; it cannot be grouped with other buildings."),
        "o5": ("Not in a cluster", "Not one of the best 3 of its portfolio near any anchor, and not an above-rate neighbour within 400 m of a cluster's anchor; or its cluster scores at or below the district rate."),
        "o6": ("Shown only under All", "It is in a cluster, but the cluster ranks below the number selected. It appears under Top 20 or All, depending on its rank.")}
for k, (t, text) in outs.items():
    N[k] = dict(kind="io", title=t, ref="scripts/map.py", lede=text, what=[text])
dq = {"q1": ("6+ residential units?", "s1"), "q2": ("Above the district rate?", "s2"), "q3": ("Meets a program test?", "s3"),
      "q4": ("In a Watchline portfolio?", "s4"), "q5": ("In a cluster of its portfolio?", "s5"), "q6": ("Cluster ranked in the top N?", "s6")}
for q, (t, ref) in dq.items():
    src = N[ref]
    N[q] = dict(kind="det", title=t, ref=src["ref"], lede=src["lede"], what=src["what"][:4], code=src.get("code"))
    if src.get("widget"):
        N[q]["widget"] = src["widget"]
N["dres"] = dict(kind="rem", title="Shown on the map", ref="scripts/map.py · build",
    lede="The building appears as a dot in its cluster's colour: full colour and a thin solid line to the anchor if it is one of the 3 core buildings, faded with a dashed line if it is a nearby extra.",
    what=["The popup gives its cluster's rank and both scores, its program basis, violations, head officer and landlord nodes."], widget="worked")
S["nodes"] = N

S["snippets"] = {
 "sql_viol": {"repo": "ad86", "path": "scripts/map.py", "start": "viol as (", "count": 6, "lang": "sql", "caption": "Open Class C violations per building."},
 "rate_fn": {"repo": "ad86", "path": "scripts/map.py", "start": "    rate = sum(l[\"openc\"] for l in lots)", "count": 3, "lang": "python", "caption": "The district's overall rate, and the candidates that pass the program test."},
 "sql_area": {"repo": "ad86", "path": "scripts/map.py", "start": "with area as (", "count": 7, "lang": "sql", "caption": "Buildings with 6+ units whose point falls inside the district polygon."},
 "sql_rs": {"repo": "ad86", "path": "scripts/map.py", "start": "       coalesce(a.year between 1 and 1973", "count": 3, "lang": "sql", "caption": "Built before 1974 with more than half of units stabilized."},
 "prog_flag": {"repo": "ad86", "path": "scripts/map.py", "start": "    flags = load_program_flags()", "count": 6, "lang": "python", "caption": "Any one reason makes a building a candidate."},
 "cypher_lot": {"repo": "ad86", "path": "scripts/map.py", "start": '    "lot_graph": """', "count": 7, "lang": "python", "caption": "Portfolio and covering landlord nodes for each lot."},
 "find_core": {"repo": "ad86", "path": "scripts/map.py", "start": "    sc = lambda b: b[\"openc\"] / b[\"units\"]", "count": 20, "lang": "python", "caption": "Try each building as anchor; its two strongest neighbours within the radius make the core."},
 "find_extra": {"repo": "ad86", "path": "scripts/map.py", "start": "            (score, _), a, core = top", "count": 8, "lang": "python", "caption": "Take the best cluster, add nearby extras, remove them, repeat; keep clusters above the district rate."},
 "assign_extra": {"repo": "ad86", "path": "scripts/map.py", "start": "    # An extra goes to the nearest anchor", "count": 9, "lang": "python", "caption": "Afterwards each extra is moved to the nearest anchor of its portfolio's kept clusters."},
 "dist_m": {"repo": "ad86", "path": "scripts/map.py", "start": "def dist_m", "count": 5, "lang": "python", "caption": "Great-circle distance in metres."},
 "rank_fn": {"repo": "ad86", "path": "scripts/map.py", "start": "def rank_portfolios(cl):", "count": 19, "lang": "python", "caption": "Weakest-core score, pooled rate for comparison, tie-breaks and rank."},
 "ev_single": {"repo": "ad86", "path": "scripts/map.py", "start": "    if len(ids) == 1:", "count": 3, "lang": "python", "caption": "One covering node is the strongest evidence."},
 "ev_weak": {"repo": "ad86", "path": "scripts/map.py", "start": "        weak = len(", "count": 7, "lang": "python", "caption": "Flags clusters joined only by address, company or Splink links."},
 "link_lines": {"repo": "ad86", "path": "scripts/map.py", "start": "    # dotted links join clusters of one portfolio", "count": 19, "lang": "python", "caption": "Clusters of one portfolio: the nearest pair of buildings, shortest links first, skipping pairs already connected."},
 "core_lines": {"repo": "ad86", "path": "scripts/map.py", "start": "        anchor = next(m for m in ms if m[\"anchor\"])", "count": 8, "lang": "python", "caption": "Solid lines join the anchor to the other core buildings."},
 "topn_js": {"repo": "ad86", "path": "scripts/map.py", "start": "function setTop(k){", "count": 8, "lang": "javascript", "caption": "The page's Top N buttons filter buildings and lines by their cluster's rank."},
 "snapshot_fn": {"repo": "ad86", "path": "scripts/map.py", "start": "def snapshot(results, args):", "count": 18, "lang": "python", "caption": "What a snapshot records."},
 "build_flags": {"repo": "ad86", "path": "scripts/build_programs.py", "start": "    flags = {}", "count": 9, "lang": "python", "caption": "ERP and financed flags by BBL."},
}
S["widgets"] = {
 "worked": {"type": "checks", "title": "Worked buildings, AD86", "default": "2406 Webster Avenue", "cases": {
  "2406 Webster Avenue": {"note": "8 units, built 1909, rent stabilized with a 420-c exemption. The anchor of cluster 17790-1 (a), #1 in AD86.", "rows": [
    ["6+ units", "8", "pass"], ["Above the district rate (0.42)", "20 open C, 2.50 per unit", "pass"],
    ["Program test", "8 of 8 stabilized; DOF exemption 420-c", "pass"], ["Watchline portfolio", "17790-1", "pass"],
    ["In a cluster", "Anchor; core with 2416 Webster (30 m, 3.25) and 2382 Webster (61 m, 2.75)", "pass"],
    ["Cluster rank in AD86", "#1 of 22 (score 2.50, this building's rate)", "pass"]],
    "verdict": {"ok": True, "text": "Shown under Top 10 in full colour. It is the weakest of the three core buildings, so it sets the score."}},
  "2201 Davidson Avenue": {"note": "48 units, built 1929. A core building of cluster 2963-1, #2 in AD86.", "rows": [
    ["6+ units", "48", "pass"], ["Above the district rate (0.42)", "269 open C, 5.60 per unit", "pass"],
    ["Program test", "ERP work order, latest 2026-11-10 (its only program basis)", "pass"], ["Watchline portfolio", "2963-1", "pass"],
    ["In a cluster", "Core; 196 m from the anchor 2290 Davidson", "pass"],
    ["Cluster rank in AD86", "#2 of 22 (score 2.36, set by 2290 Davidson, not this building)", "pass"]],
    "verdict": {"ok": True, "text": "Shown under Top 10 in full colour. Its high rate does not raise the score, and its only program basis is the weakest kind."}},
  "2358 Webster Avenue": {"note": "27 units, built 1917, same portfolio as 2406 Webster.", "rows": [
    ["6+ units", "27", "pass"], ["Above the district rate (0.42)", "42 open C, 1.56 per unit", "pass"],
    ["Program test", "26 of 27 stabilized; ERP work order", "pass"], ["Watchline portfolio", "17790-1", "pass"],
    ["In a cluster", "Extra: 160 m from the anchor, but two other buildings rate higher (3.25, 2.75)", "info"],
    ["Cluster rank in AD86", "#1 of 22; does not change the score", "info"]],
    "verdict": {"ok": True, "text": "Shown faded with a dashed line, as context for the cluster. It is one of 6 nearby extras."}}}},
 "ranking": {"type": "checks", "title": "Worked clusters, AD86", "default": "2963-1 (#2)", "cases": {
  "17790-1 (a) (#1)": {"note": "Heng Ly and another head officer; three 8-unit buildings on Webster Avenue plus 6 nearby extras. 134 lots citywide.", "rows": [
    ["Buildings in the cluster", "3 core + 6 extras (145 units)", "info"], ["Weakest core building (sets the rank)", "2406 Webster, 2.50", "pass"],
    ["Pooled rate, whole cluster", "180 ÷ 145 = 1.24", "info"], ["Rank", "#1 of 22", "pass"]],
    "verdict": {"ok": True, "text": "Shown under Top 10, Top 20 and All. The core three are far worse than the pooled rate suggests."}},
  "2963-1 (#2)": {"note": "Head officer Salvatore Davola; corporate owner Neighborhood Restore. 113 lots citywide.", "rows": [
    ["Buildings in the cluster", "3 core (162 units)", "info"], ["Open Class C", "611", "info"],
    ["Weakest core building (sets the rank)", "2290 Davidson, 130 ÷ 55 = 2.36", "pass"], ["Pooled rate", "611 ÷ 162 = 3.77", "info"],
    ["Rank", "#2 of 22", "pass"]],
    "verdict": {"ok": True, "text": "Shown under Top 10, Top 20 and All. Scoring by the pooled rate would put it first."}},
  "2061-1 (#11)": {"note": "David Tennenbaum, plus one building under Senad Toskic. 104 lots citywide.", "rows": [
    ["Buildings in the cluster", "3 core + 1 extra (139 units)", "info"], ["Open Class C", "143", "info"],
    ["Weakest core building (sets the rank)", "2300 Grand Concourse, 54 ÷ 68 = 0.79", "fail"], ["Pooled rate", "143 ÷ 139 = 1.03", "info"],
    ["Rank", "#11 of 22 (#10 scores 0.88)", "fail"]],
    "verdict": {"ok": False, "text": "Not under Top 10; shown under Top 20 and All. One very bad building (2390 Creston, 2.65) is held back by a weaker one."}}}},
}
S["default_node"] = "s6"
S["labels"] = {"nums": "AD86 numbers"}
out = Path(__file__).resolve().parent / "cluster-explainer-spec.json"
out.write_text(json.dumps(S, indent=1, ensure_ascii=False).replace("`", "") + "\n")
print(f"wrote {out}")
