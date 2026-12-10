"""Generate docs-src/cluster-explainer-spec.json for the pipeline-explainer skill.

  python3 docs-src/mkspec.py
  python3 ~/code/WatchlineQA/.claude/skills/pipeline-explainer/scripts/build.py \
      docs-src/cluster-explainer-spec.json docs-src/cluster-explainer.html --local output/explainer-preview.html

Numbers are from AD86 runs on 2026-12-10 (HPD inspections through 2026-11-26). Code snippets are pinned
to SHA below, which must be a pushed commit; re-check every snippet's start text after changing map.py.
"""
import json
from pathlib import Path

SHA = "90df95e"
S = {}
S["title"] = "Cluster building process"
S["eyebrow"] = "Working map · WatchlinePiP"
S["heading"] = "How a building ends up on the map"
S["intro"] = ("The map shows clusters: three or more buildings of one Watchline portfolio that sit close together, "
  "are in the top half of their Assembly district for open Class C violations per unit, and meet a program test. "
  "Portfolios with a cluster are then ranked by violations per unit, and the map shows the top 10, the top 20 or all. "
  "Click a box on either view to see what the code does, the numbers for AD86 and the pinned code. "
  "The ownership grouping comes from a separate pipeline that is being tuned, so the weakest evidence is at stage 7. "
  "Numbers are from a run on 2026-12-10 (HPD inspections through 2026-11-26).")
S["repos"] = {"ad86": {"path": "~/code/AD86", "sha": SHA, "slug": "bobflagg/WatchlinePiP", "label": "WatchlinePiP"}}


def v(id, label, layout, title, desc, **kw):
    d = dict(id=id, label=label, layout=layout, title=title, desc=desc); d.update(kw); return d


pipe_items = [
 {"id": "s1", "kind": "det", "title": "1 · Buildings in the district", "sub": "6+ residential units, from PLUTO"},
 {"id": "s2", "kind": "det", "title": "2 · Violations per unit", "sub": "keep the district's top 50%", "label_before": "all buildings"},
 {"id": "s3", "kind": "warn", "title": "3 · Program test", "sub": "any of six program reasons", "label_before": "top 50%"},
 {"id": "s4", "kind": "ml", "title": "4 · Watchline portfolio", "sub": "graph portfolioId for each building", "label_before": "pass the test"},
 {"id": "s5", "kind": "det", "title": "5 · Cluster rule", "sub": "3+ of one portfolio within 400 m", "label_before": "in a portfolio"},
 {"id": "s6", "kind": "det", "title": "6 · Rank portfolios", "sub": "pooled open Class C per unit", "label_before": "clusters"},
 {"id": "s7", "kind": "warn", "title": "7 · Ownership evidence", "sub": "how the landlord nodes are linked", "label_before": "ranked portfolios"},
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
      ("q2", "In the district's top 50%?", "open Class C per unit", "o2", "Below the cut", "building left out"),
      ("q3", "Meets a program test?", "any one of six", "o3", "No program basis", "building left out"),
      ("q4", "In a Watchline portfolio?", "graph lookup", "o4", "No portfolio", "building left out"),
      ("q5", "2+ others of the portfolio nearby?", "within 400 m of an anchor, all pass", "o5", "Not in a cluster", "building left out"),
      ("q6", "Portfolio ranked in the top N?", "N = 10 or 20 on the page", "o6", "Shown only under All", "or a larger N")]
nodes_m, edges = [], []
y = 24
for i, (q, t, sub, o, ot, osub) in enumerate(qs):
    nodes_m.append({"id": q, "kind": "det", "x": 40, "y": y, "w": 300, "h": 50, "title": t, "sub": sub})
    nodes_m.append({"id": o, "kind": "io", "x": 420, "y": y, "w": 220, "h": 50, "title": ot, "sub": osub})
    edges.append({"from": q, "to": o, "label": "no"})
    if i < len(qs) - 1:
        edges.append({"from": q, "to": qs[i + 1][0], "label": "yes"})
    y += 76
nodes_m.append({"id": "dres", "kind": "rem", "x": 40, "y": y, "w": 300, "h": 50, "title": "Shown on the map", "sub": "dot, dashed lines, rank, ownership badge"})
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
 "Count each building's open Class C HPD violations, divide by units, rank it against every other 6+ unit building in the same district, and keep the top half.",
 ["Open Class C = `hpd_violations` rows with class C and status Open; inspection date is not used to exclude any.",
  "The percentile uses `percent_rank()` over all 6+ unit buildings in the district, before the program test is applied.",
  "A building needs a percentile of at least 0.50 (`--cut`, the district's top 50%). The cut is fixed when the map is built; the page does not change it.",
  "Percentiles are per district, so the top 50% is a different violation level in different districts."],
 nums=[["601", "buildings at or above the 50th percentile in AD86"]],
 open=["About 21% of open Class C violations in AD86 were inspected before 2022. Old and recent violations count equally.",
       "The popup shows the count since 2024-12-01, but the ranking uses all open violations.",
       "The 50% cut was chosen so that the top 10, top 20 and all options differ in AD86 (24 portfolios). A stricter cut leaves fewer portfolios to rank."],
 code=["sql_viol", "sql_pr", "cands"])
node("s3", "warn", "3 · Program test", "scripts/map.py · SQL_LOTS, fetch",
 "A building stays only if there is a reason to think it is in an affordability or enforcement program. Any one of six reasons is enough.",
 ["Built before 1974 and more than half of units rent stabilized (2024 tax-bill counts).",
  "A DOF exemption: Article XI, 420-c, Mitchell-Lama, NYCHA, UDAAP or HDFC (latest exemption year).",
  "An open (PENDING) HPD 7A case.",
  "On the HPD Alternative Enforcement Program list (an address list matched to PLUTO).",
  "An HPD emergency repair (ERP) work order created since 2024-12-09 (OMO or HWO charges, not demolition).",
  "In HPD's Affordable Housing Production by Building (any start date).",
  "The last three come from `data/programs/program_flags.json`, built by `scripts/build_programs.py`."],
 nums=[["557 of 601", "buildings in the top 50% that pass"], ["454 / 66 / 2 / 17 / 419 / 55", "pass by rent stab. / exemption / 7A / AEP / ERP / financed (overlapping)"], ["64", "pass only through ERP"]],
 open=["ERP is broad: about 18,000 buildings citywide have a work order in the window. 64 of the 557 qualify only through it; treat them as the weakest program evidence.",
       "32 of 250 AEP addresses did not match a PLUTO address.",
       "Rent stabilization uses tax-bill unit counts, not DHCR registrations; 2390 Creston shows 21 stabilized units of 20."],
 code=["sql_rs", "prog_flag"], tag="Broadest test")
node("s4", "ml", "4 · Watchline portfolio", "scripts/map.py · Q['lot_graph']",
 "Each surviving building is looked up in the JustFix knowledge graph to get its Watchline `portfolioId`. Buildings with no portfolio are dropped.",
 ["Cypher: `Lot` to `Watchline_Portfolio` via `IN_WATCHLINE_PORTFOLIO`; the first `portfolioId` is used.",
  "The covering `Landlord` nodes are fetched in the same query for stage 7.",
  "The portfolio itself is produced upstream: Landlord nodes are linked by name, address, deed, curation or a probabilistic Splink match, and portfolios are the connected groups. That pipeline is not in this repo and is being tuned."],
 nums=[["556 of 557", "candidates in AD86 that are in a portfolio"], ["104", "lots citywide in portfolio 2061-1"]],
 open=["Everything downstream depends on this assignment. When the portfolio pipeline changes, clusters and ranks change; that is why snapshots and the diff script exist."],
 code=["cypher_lot"])
node("s5", "det", "5 · Cluster rule", "scripts/map.py · find_clusters",
 "Within each portfolio, a building is an anchor if at least 3 buildings of that portfolio (itself included) lie within 400 m of it. Every building near a qualifying anchor joins the cluster.",
 ["Only buildings that already passed stages 2 to 4 are considered, so every member is in the district's top 50% on its own.",
  "Distance is great-circle (haversine) between lot points, in metres.",
  "The test is distance to an anchor, not distance between every pair, so a long chain of buildings can be one cluster.",
  "All of a portfolio's cluster buildings in the district are treated together in stage 6, even if they form separate groups."],
 nums=[["162 · 24", "buildings · portfolios in clusters in AD86"]],
 open=["400 m is an assumption for the \"5-block radius\"; it is a parameter (`--radius`).",
       "The rule is anchor-based, so two members of a cluster can be more than 400 m apart."],
 code=["find_clusters", "dist_m"], widget="worked")
node("s6", "det", "6 · Rank portfolios", "scripts/map.py · rank_portfolios",
 "Portfolios with a cluster are ranked within the district by open Class C per unit over their cluster buildings. The page shows the top 10, the top 20 or all of them.",
 ["Score = total open Class C ÷ total units across the portfolio's cluster buildings (pooled), so larger buildings weigh more.",
  "The mean of the buildings' own rates is computed too and shown in the legend and popup, but does not set the rank.",
  "Ties go to more open Class C, then more buildings, then the portfolioId.",
  "This follows JustFix's reading of \"top ten portfolios\": ten is a loose cap, and \"top\" means violations per unit across the portfolio's qualifying buildings."],
 nums=[["24", "ranked portfolios in AD86"], ["37 · 131 · 162", "buildings shown at top 10 · top 20 · all"], ["3.77", "pooled score of #1, 2963-1 (611 open C on 162 units)"], ["0.95", "score of #10, 125-1"]],
 open=["Per-unit ranking favours small portfolios with a few very bad buildings. The largest in AD86, 17792-1 (43 buildings), is #11 pooled and would be #9 on the mean.",
       "Pooled versus mean is provisional; both are shown so the choice can be revisited.",
       "39 of 65 districts have fewer than 10 ranked portfolios, so top 10, top 20 and all show the same map there."],
 code=["rank_fn"], widget="ranking")
node("s7", "warn", "7 · Ownership evidence", "scripts/map.py · evidence",
 "For each ranked portfolio, the code looks at the Landlord nodes covering its cluster buildings and the Watchline links between them, and labels how strongly the buildings are tied to one owner.",
 ["One node covers every building: strongest.",
  "Several nodes with direct links: shown with the link types (NAME, DEED, CURATION, ADDRESS, SPLINK). A note appears when only address or Splink links join them.",
  "Several nodes with no direct link: the shortest Watchline path (up to 6 hops) is shown, or \"no path\".",
  "A shared address or a probabilistic match is a hint, not proof, and absence of a link does not show the owners differ."],
 nums=[["2 nodes", "cover 2061-1: David Tennenbaum (3 buildings) and Senad Toskic (2380 Creston), linked by a shared business address only"]],
 measured=["The first three buildings of 2061-1 were cross-checked against HPD registrations on 2026-12-09 (at the old top-25% cut): all list David Tennenbaum as head officer, each through its own LLC. That was an automated check, not a human review. 2380 Creston, added at the 50% cut, is unchecked."],
 open=["This is the weakest stage: it inherits every assumption of the portfolio pipeline, and the label describes graph links, not legal ownership.",
       "The rank does not consider evidence strength: a portfolio joined only by a shared address can rank #1.",
       "Not yet checked for any cluster: ACRIS deeds, Department of State filings, Who Owns What."],
 code=["ev_single", "ev_weak"])
node("s8", "rem", "8 · Map and snapshot", "scripts/map.py · build, render, snapshot",
 "The results are written to a standalone HTML map and, on request, to a JSON snapshot so later runs can be compared.",
 ["The page embeds each district's boundary, buildings, dashed cluster lines (a minimum spanning tree), ranks and evidence; the Top 10 / Top 20 / All buttons filter by rank.",
  "`--snapshot` records, for every district, each ranked portfolio's rank, pooled and mean score, building BBLs, units, open Class C count and landlord node ids.",
  "`scripts/diff_snapshots.py` lists clusters added, removed, changed or moved between two snapshots and rank changes, such as a portfolio leaving the top 10; hand-verified clusters are flagged if their buildings change."],
 nums=[["715", "ranked portfolios in the baseline snapshot (all 65 districts)"]],
 open=["The baseline (2026-12-10) is from before portfolio-pipeline tuning. See VERIFICATION.md for how to check a cluster."],
 code=["topn_js", "snapshot_fn"])
node("files", "io", "Program lists (files, 7A)", "scripts/build_programs.py",
 "AEP, ERP and HPD-financed lists, aggregated by BBL into one JSON file; 7A is read from the database.",
 ["AEP: a provided address list, matched to PLUTO by address.", "ERP: HPD OMO and HWO charges since a cutoff date.", "Financed: HPD Affordable Housing Production by Building.", "7A: `hpd_litigations`, case type 7A, status PENDING."],
 code=["build_flags"])
node("graph", "io", "JustFix knowledge graph", "Neo4j (`justfix`)",
 "Source of portfolios and landlord links. Read-only from this project.",
 ["`Lot`, `Landlord` and `Watchline_Portfolio` nodes; `CONNECTED_BY_*` edges flagged `inWatchline`."])
outs = {"o1": ("Not considered", "Fewer than 6 residential units, or no coordinates. It is never ranked."),
        "o2": ("Below the cut", "Open Class C per unit is below the district's median. A looser --cut would let it in."),
        "o3": ("No program basis", "None of the six program reasons apply, so it is dropped even if its violation rate is high."),
        "o4": ("No portfolio", "No Watchline portfolio in the graph; it cannot be grouped with other buildings."),
        "o5": ("Not in a cluster", "Fewer than 3 buildings of its portfolio qualify within 400 m of any anchor."),
        "o6": ("Shown only under All", "It is in a cluster, but its portfolio ranks below the number selected. It appears under Top 20 or All, depending on its rank.")}
for k, (t, text) in outs.items():
    N[k] = dict(kind="io", title=t, ref="scripts/map.py", lede=text, what=[text])
dq = {"q1": ("6+ residential units?", "s1"), "q2": ("In the district's top 50%?", "s2"), "q3": ("Meets a program test?", "s3"),
      "q4": ("In a Watchline portfolio?", "s4"), "q5": ("2+ others of the portfolio nearby?", "s5"), "q6": ("Portfolio ranked in the top N?", "s6")}
for q, (t, ref) in dq.items():
    src = N[ref]
    N[q] = dict(kind="det", title=t, ref=src["ref"], lede=src["lede"], what=src["what"][:4], code=src.get("code"))
    if src.get("widget"):
        N[q]["widget"] = src["widget"]
N["dres"] = dict(kind="rem", title="Shown on the map", ref="scripts/map.py · build",
    lede="The building appears as a dot in its portfolio's colour, joined by dashed lines to the rest of the cluster, with the portfolio's rank and ownership badge in the legend.",
    what=["The popup gives its portfolio's rank and both scores, its program basis, violations, head officer and landlord nodes."], widget="worked")
S["nodes"] = N

S["snippets"] = {
 "sql_area": {"repo": "ad86", "path": "scripts/map.py", "start": "with area as (", "count": 7, "lang": "sql", "caption": "Buildings with 6+ units whose point falls inside the district polygon."},
 "sql_viol": {"repo": "ad86", "path": "scripts/map.py", "start": "viol as (", "count": 6, "lang": "sql", "caption": "Open Class C violations per building."},
 "sql_pr": {"repo": "ad86", "path": "scripts/map.py", "start": "       round(coalesce(v.openc, 0)::numeric / a.units, 3)::float8 as pu,", "count": 2, "lang": "sql", "caption": "Violations per unit and its percentile rank within the district."},
 "cands": {"repo": "ad86", "path": "scripts/map.py", "start": "    cands = [l for l in lots if l[\"pr\"] >= args.cut and l[\"prog\"]]", "count": 1, "lang": "python", "caption": "The fixed building cut (default 0.50) and the program test."},
 "sql_rs": {"repo": "ad86", "path": "scripts/map.py", "start": "       coalesce(a.year between 1 and 1973", "count": 3, "lang": "sql", "caption": "Built before 1974 with more than half of units stabilized."},
 "prog_flag": {"repo": "ad86", "path": "scripts/map.py", "start": "    flags = load_program_flags()", "count": 6, "lang": "python", "caption": "Any one reason makes a building a candidate."},
 "cypher_lot": {"repo": "ad86", "path": "scripts/map.py", "start": '    "lot_graph": """', "count": 7, "lang": "python", "caption": "Portfolio and covering landlord nodes for each lot."},
 "find_clusters": {"repo": "ad86", "path": "scripts/map.py", "start": "def find_clusters", "count": 12, "lang": "python", "caption": "Anchor-based cluster rule."},
 "dist_m": {"repo": "ad86", "path": "scripts/map.py", "start": "def dist_m", "count": 5, "lang": "python", "caption": "Great-circle distance in metres."},
 "rank_fn": {"repo": "ad86", "path": "scripts/map.py", "start": "def rank_portfolios(cl):", "count": 18, "lang": "python", "caption": "Pooled score, mean for comparison, tie-breaks and rank."},
 "ev_single": {"repo": "ad86", "path": "scripts/map.py", "start": "    if len(ids) == 1:", "count": 3, "lang": "python", "caption": "One covering node is the strongest evidence."},
 "ev_weak": {"repo": "ad86", "path": "scripts/map.py", "start": "        weak = len(", "count": 7, "lang": "python", "caption": "Flags clusters joined only by address or Splink links."},
 "topn_js": {"repo": "ad86", "path": "scripts/map.py", "start": "function setTop(k){", "count": 8, "lang": "javascript", "caption": "The page's Top N buttons filter buildings and lines by their portfolio's rank."},
 "snapshot_fn": {"repo": "ad86", "path": "scripts/map.py", "start": "def snapshot(results, args):", "count": 17, "lang": "python", "caption": "What a snapshot records."},
 "build_flags": {"repo": "ad86", "path": "scripts/build_programs.py", "start": "    flags = {}", "count": 9, "lang": "python", "caption": "ERP and financed flags by BBL."},
}
S["widgets"] = {
 "worked": {"type": "checks", "title": "Worked buildings, AD86 (cut: top 50%)", "default": "2300 Grand Concourse", "cases": {
  "2300 Grand Concourse": {"note": "68 units, built 1940, owner 2300 GC LLC.", "rows": [
    ["6+ units", "68", "pass"], ["Percentile in AD86 (need ≥ 50)", "79.3 (54 open C, 0.79 per unit)", "pass"],
    ["Program test", "68 of 68 stabilized; ERP order 2026-11-20", "pass"], ["Watchline portfolio", "2061-1", "pass"],
    ["Within 400 m of an anchor with 2 others", "106 m to 2295 GC, 266 m to 2380 Creston, 310 m to 2390 Creston", "pass"],
    ["Portfolio rank in AD86", "#7 (1.03 pooled)", "pass"]],
    "verdict": {"ok": True, "text": "Shown under Top 10, in portfolio 2061-1."}},
  "2390 Creston Avenue": {"note": "20 units, built 1911, owner 2390 C LLC.", "rows": [
    ["6+ units", "20", "pass"], ["Percentile in AD86 (need ≥ 50)", "96.8 (53 open C, 2.65 per unit)", "pass"],
    ["Program test", "21 of 20 stabilized (source quirk)", "pass"], ["Watchline portfolio", "2061-1", "pass"],
    ["Within 400 m of an anchor with 2 others", "48 m to 2380 Creston, 310 m to 2300 GC, 339 m to 2295 GC", "pass"],
    ["Portfolio rank in AD86", "#7 (1.03 pooled)", "pass"]],
    "verdict": {"ok": True, "text": "Shown under Top 10; the highest violation rate in 2061-1."}},
  "2380 Creston Avenue": {"note": "20 units, built 1915, owner 2380 C LLC; same portfolio, different head officer.", "rows": [
    ["6+ units", "20", "pass"], ["Percentile in AD86 (need ≥ 50)", "66.0 (10 open C, 0.50 per unit)", "pass"],
    ["Program test", "21 of 20 stabilized; ERP order 2026-03-06", "pass"], ["Watchline portfolio", "2061-1 (via a second landlord node)", "pass"],
    ["Within 400 m of an anchor with 2 others", "48 m to 2390 Creston, 266 m to 2300 GC", "pass"],
    ["Portfolio rank in AD86", "#7 (1.03 pooled)", "pass"]],
    "verdict": {"ok": True, "text": "Shown under Top 10. It joins 2061-1 only through a landlord node linked to Tennenbaum's by a shared business address; that link is unchecked."}}}},
 "ranking": {"type": "checks", "title": "Worked portfolios, AD86", "default": "2061-1 (#7)", "cases": {
  "2963-1 (#1)": {"note": "Head officer Salvatore Davola; corporate owner Neighborhood Restore. 113 lots citywide.", "rows": [
    ["Cluster buildings in AD86", "3 (162 units)", "info"], ["Open Class C", "611", "info"],
    ["Pooled score (sets the rank)", "611 ÷ 162 = 3.77", "pass"], ["Mean of building rates", "3.85", "info"],
    ["Rank", "#1 of 24", "pass"]],
    "verdict": {"ok": True, "text": "Shown under Top 10, Top 20 and All."}},
  "2061-1 (#7)": {"note": "David Tennenbaum, plus one building under Senad Toskic. 104 lots citywide.", "rows": [
    ["Cluster buildings in AD86", "4 (139 units)", "info"], ["Open Class C", "143", "info"],
    ["Pooled score (sets the rank)", "143 ÷ 139 = 1.03", "pass"], ["Mean of building rates", "1.20 (2390 Creston's 2.65 lifts it)", "info"],
    ["Rank", "#7 of 24", "pass"]],
    "verdict": {"ok": True, "text": "Shown under Top 10, Top 20 and All."}},
  "17792-1 (#11)": {"note": "Heng Ly (United Neighbors, HDFCs); the largest portfolio in AD86.", "rows": [
    ["Cluster buildings in AD86", "43 (1,268 units)", "info"], ["Open Class C", "1,035", "info"],
    ["Pooled score (sets the rank)", "1,035 ÷ 1,268 = 0.82", "fail"], ["Mean of building rates", "1.07 (would be #9)", "info"],
    ["Rank", "#11 of 24 (#10 scores 0.95)", "fail"]],
    "verdict": {"ok": False, "text": "Not under Top 10; shown under Top 20 and All."}}}},
}
S["default_node"] = "s6"
S["labels"] = {"nums": "AD86 numbers"}
out = Path(__file__).resolve().parent / "cluster-explainer-spec.json"
out.write_text(json.dumps(S, indent=1, ensure_ascii=False).replace("`", "") + "\n")
print(f"wrote {out}")
