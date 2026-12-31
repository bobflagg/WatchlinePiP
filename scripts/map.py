#!/usr/bin/env python3
"""
map.py - map clusters of high open Class C HPD violations in NYC Assembly districts, by portfolio.

For each selected Assembly district (default: all 65) it asks: "where do 3 buildings of one Watchline
portfolio, within a few blocks of a central building, each have a high rate of open Class C violations
per unit and meet a program test?" Each such cluster is scored by its weakest building, and the
clusters are ranked by that score. The output is one standalone MapLibre HTML page with a borough and
district picker and a choice of how many clusters to show (default: top 10, 20, all).

Pipeline (run once per district)
--------------------------------
  1. Postgres: every building with 6+ residential units inside the district boundary (point-in-polygon),
     with open Class C violations, violations per unit and its percentile rank within the district, a
     "pre-1974 and mostly rent stabilized" flag, DOF exemptions, and open 7A cases.
  2. Keep buildings that pass the program test (--cut, default 0, can pre-filter by district percentile).
     The district rate is its total open Class C divided by its total units (all 6+ unit buildings).
  3. Neo4j: each building's Watchline portfolioId (IN_PORTFOLIO) and covering Landlord nodes.
  4. A building's score is its open Class C per unit. A cluster is an anchor plus the other
     --min-cluster - 1 buildings of its portfolio within --radius metres of it (default 400 m, about
     five short Bronx blocks), chosen to make the weakest building as strong as possible; that
     minimum is the cluster score. Clusters with the best score are taken first and their buildings
     removed (so a portfolio can have several, marked (a), (b)). Other buildings of the portfolio
     within the radius of the anchor and above the district rate are shown as nearby extras and do not
     change the score. Only clusters scoring above the district rate are kept.
  5. Rank clusters by score (ties: more open Class C); the page shows the top --tops of them.
  6. Neo4j: CONNECTED_BY_* edges between the cluster's Landlord nodes -> ownership evidence.
  7. Postgres: HPD head officer / corporate owner. Write a standalone HTML page, and optionally a JSON
     snapshot of the ranked clusters (--snapshot) for scripts/diff_snapshots.py.

Program test (a building needs at least one)
  - built before 1974 and more than half of units rent stabilized (rentstab_v2, 2024),
  - a DOF exemption in EXEMPT_CODES (Article XI, 420-c, Mitchell-Lama, NYCHA, UDAAP, HDFC),
  - an open (PENDING) HPD 7A case (hpd_litigations),
  - currently active in the HPD Alternative Enforcement Program (hpd_aep, any round),
  - an Emergency Repair Program work order since 2024-12-09 (--erp-since; hpd_omo_charges +
    hpd_hwo_charges, excluding commercial demolition), or
  - in HPD's Affordable Housing Production by Building (hpd_affordable_building).
  Optional --exclude-hdfc: also drop buildings held by an HDFC (exemption name or HPD corporate owner name).

Districts: boundaries come from --boundary (default data/boundary/all_ad.geojson, 65 districts) and
names from --names; pick districts with --districts (e.g. 86 or 85,86,87). Fixture mode replays saved
query results and covers AD86 only.

Usage
-----
  python map.py                                  # live, all districts: needs NEO4J_* and JUSTFIX_DATABASE_URL
  python map.py --districts 86 --out output/ad86.html   # one district
  python map.py --cut 0.5 --tops 5,10,all --default-top 5   # also require the district's top 50%; offer top 5/10/all
  python map.py --fixture ../data/fixtures/ad86_clusters.json --out output/ad86_clusters.html

Environment (live mode)
-----------------------
  Read from a .env file with python-dotenv (searched from the current directory up, then the project
  root; --env-file to point at another). Variables already set in the shell take precedence.
  NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD   [NEO4J_DATABASE optional]
  JUSTFIX_DATABASE_URL, e.g. postgresql://user:pw@host:5432/nycdb
  (the database with pluto_latest, hpd_* including hpd_aep, the charge and affordable tables,
  dof_exemptions, rentstab_v2)

Dependencies: neo4j, psycopg2, python-dotenv (listed in pyproject.toml; none needed with --fixture)
"""
from __future__ import annotations

import argparse
import collections
import colorsys
import datetime
import html
import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# --------------------------------------------------------------------------- constants

PALETTE = ["#2563eb", "#dc2626", "#d97706", "#059669", "#7c3aed", "#0891b2",
           "#db2777", "#65a30d", "#ea580c", "#0d9488", "#a16207", "#c026d3"]
# DOF exemption codes treated as an affordability-program signal (see module docstring).
EXEMPT_CODES = (5130, 1301, 5109, 5101, 5112, 5106)   # Art. XI, 420-c, Mitchell-Lama, NYCHA, UDAAP, HDFC
SHARED_GAP = 50   # CIE Lab distance a colour must keep from the colours of portfolios with several clusters
EARTH_R = 6370986.0                                    # metres; matches PostGIS ST_DistanceSphere

# --------------------------------------------------------------------------- queries

# Params: poly (GeoJSON geometry text), min_units, recent_since (date), erp_since (date), codes (int[]).
SQL_LOTS = """
with area as (
  select p.bbl, p.address, p.unitsres as units, nullif(p.yearbuilt, 0) as year,
         p.latitude::float8 as lat, p.longitude::float8 as lon
  from pluto_latest p
  where p.unitsres >= %(min_units)s and p.latitude is not null
    and ST_Intersects(ST_SetSRID(ST_MakePoint(p.longitude::float8, p.latitude::float8), 4326),
                      ST_SetSRID(ST_GeomFromGeoJSON(%(poly)s), 4326))),
viol as (
  select bbl, count(*) as openc,
         count(*) filter (where inspectiondate >= %(recent_since)s::date) as recent
  from hpd_violations
  where class = 'C' and violationstatus = 'Open' and bbl in (select bbl from area)
  group by bbl),
prog as (
  select e.bbl, string_agg(distinct coalesce(c.description, e.exmpcode::text), ', ') as programs
  from dof_exemptions e
  left join dof_exemption_classification_codes c on c.exemptcode = e.exmpcode
  where e.year = (select max(year) from dof_exemptions)
    and e.exmpcode = any(%(codes)s) and e.bbl in (select bbl from area)
  group by e.bbl),
l7a as (
  select bbl from hpd_litigations
  where casetype = '7A' and casestatus = 'PENDING' and bbl in (select bbl from area)
  group by bbl),
aep as (
  select bbl from hpd_aep
  where currentstatus = 'AEP Active' and bbl in (select bbl from area)
  group by bbl),
erp as (
  select bbl, max(created)::date::text as last
  from (select bbl, omocreatedate as created, iscommercialdemolition::text as demolition
        from hpd_omo_charges where bbl in (select bbl from area)
        union all
        select bbl, hwocreatedate, iscommercialdemolition::text
        from hpd_hwo_charges where bbl in (select bbl from area)) w
  where created >= %(erp_since)s::date and demolition is distinct from 'COMM DEMOL'
  group by bbl),
fin as (
  select bbl, max(projectstartdate)::date::text as last
  from hpd_affordable_building
  where bbl in (select bbl from area)
  group by bbl)
select a.bbl, a.address, a.units, a.year, a.lat, a.lon,
       coalesce(v.openc, 0) as openc, coalesce(v.recent, 0) as recent,
       round(coalesce(v.openc, 0)::numeric / a.units, 3)::float8 as pu,
       round(percent_rank() over (order by coalesce(v.openc, 0)::float8 / a.units)::numeric, 4)::float8 as pr,
       coalesce(a.year between 1 and 1973 and r.uc2024 > a.units * 0.5, false) as rs,
       r.uc2024 as rsunits,
       (g.bbl is not null) as afford, g.programs,
       (z.bbl is not null) as sevena,
       case when ap.bbl is not null then 1 end as aep,
       er.last as erp,
       case when fi.bbl is not null then coalesce(fi.last, 'date unknown') end as fin
from area a
left join viol v using (bbl)
left join rentstab_v2 r on r.ucbbl = a.bbl
left join prog g on g.bbl = a.bbl
left join l7a z on z.bbl = a.bbl
left join aep ap on ap.bbl = a.bbl
left join erp er on er.bbl = a.bbl
left join fin fi on fi.bbl = a.bbl"""

SQL_HPD = """
select distinct on (trim(r.bbl), c.type) trim(r.bbl) as bbl, c.type,
       case when c.type = 'CorporateOwner' then c.corporationname
            else trim(concat_ws(' ', c.firstname, c.lastname)) end as name
from hpd_registrations r
join hpd_contacts c on c.registrationid = r.registrationid
where trim(r.bbl) = any(%(bbls)s) and c.type in ('HeadOfficer', 'CorporateOwner')
order by trim(r.bbl), c.type, r.lastregistrationdate desc nulls last, r.registrationid desc"""

# Optional "not held by an HDFC" test (--exclude-hdfc). A building is flagged if a DOF exemption name or the
# HPD corporate owner name matches HDFC_PATTERN (a POSIX regex, case-insensitive); exemptions count for the latest year only. Params: bbls, pat.
HDFC_PATTERN = r"(HDFC|HOUSING DEV|HSG DEV|DEVELOPMENT FUND)"
SQL_HDFC = """
select b.bbl,
  exists (select 1 from dof_exemptions e
          where e.bbl = b.bbl and e.exname ~* %(pat)s
            and e.year = (select max(year) from dof_exemptions)) as exempt_hdfc,
  exists (select 1 from hpd_registrations r
          join hpd_contacts c on c.registrationid = r.registrationid
          where trim(r.bbl) = b.bbl and c.type = 'CorporateOwner'
            and c.corporationname ~* %(pat)s) as hpd_owner_hdfc
from unnest(%(bbls)s::text[]) as b(bbl)"""

# Borough of every tax lot inside the district (to name the district's majority borough).
SQL_BORO = """
select p.borocode, count(*) as n from pluto_latest p
where p.latitude is not null
  and ST_Intersects(ST_SetSRID(ST_MakePoint(p.longitude::float8, p.latitude::float8), 4326),
                    ST_SetSRID(ST_GeomFromGeoJSON(%(poly)s), 4326))
group by p.borocode"""

BOROUGHS = {"1": "Manhattan", "2": "Bronx", "3": "Brooklyn", "4": "Queens", "5": "Staten Island"}

SQL_META = """select max(inspectiondate)::text as data_through
              from hpd_violations where inspectiondate <= current_date"""

Q = {
    # portfolio (Watchline) and covering landlord nodes for each lot
    "lot_graph": """
        UNWIND $bbls AS bbl
        MATCH (l:Lot {bbl: bbl})
        OPTIONAL MATCH (l)-[:IN_PORTFOLIO]->(p:Portfolio)
        WITH l, head(collect(DISTINCT p.portfolioId)) AS pid
        RETURN l.bbl AS bbl, pid,
               [(x:Landlord)-[:COVERS]->(l) | {nodeId: x.nodeId, name: x.name, addr: x.businessAddress}] AS landlords""",
    # edges directly between landlord nodes
    "edges": """
        MATCH (a:Landlord)-[r]-(b:Landlord)
        WHERE a.nodeId IN $ids AND b.nodeId IN $ids AND a.nodeId < b.nodeId
          AND type(r) STARTS WITH 'CONNECTED_BY'
        RETURN a.nodeId AS a, b.nodeId AS b, type(r) AS type, r.weight AS weight""",
    # shortest path between two landlord nodes with no direct edge
    "path": """
        MATCH (a:Landlord {nodeId: $a}), (b:Landlord {nodeId: $b})
        MATCH path = shortestPath((a)-[:CONNECTED_BY_NAME|CONNECTED_BY_ADDRESS|CONNECTED_BY_SPLINK|CONNECTED_BY_DEED|CONNECTED_BY_CURATION|CONNECTED_BY_COMPANY*..6]-(b))
        RETURN $a AS a, $b AS b, length(path) AS hops,
               [n IN nodes(path) | {nodeId: n.nodeId, name: n.name, addr: n.businessAddress}] AS nodes,
               [r IN relationships(path) | {type: type(r), weight: r.weight}] AS edges""",
    "portfolio_info": """
        UNWIND $pids AS pid
        MATCH (p:Portfolio {portfolioId: pid})
        RETURN pid, size([(x:Lot)-[:IN_PORTFOLIO]->(p) | x]) AS nLots""",
}

# --------------------------------------------------------------------------- backends


PG_ENV = ("JUSTFIX_DATABASE_URL",)


def pg_dsn(environ=None):
    """Postgres DSN holding PLUTO, HPD and DOF tables (the JustFix/NYCDB database): first of PG_ENV that is set."""
    environ = os.environ if environ is None else environ
    return next((environ[k] for k in PG_ENV if environ.get(k)), None)


class LiveBackend:
    chunk_size = 500

    def __init__(self):
        self.recorded: dict[str, list] = collections.defaultdict(list)
        self._driver = None
        self._pg = None

    def _neo(self):
        if self._driver is None:
            from neo4j import GraphDatabase
            uri, user, pw = (os.environ.get(k) for k in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"))
            if not (uri and user and pw):
                sys.exit("Set NEO4J_URI, NEO4J_USER and NEO4J_PASSWORD in .env (or use --fixture).")
            self._driver = GraphDatabase.driver(uri, auth=(user, pw))
        return self._driver

    def _pgconn(self):
        if self._pg is None:
            import psycopg2
            import psycopg2.extras
            dsn = pg_dsn()
            if not dsn:
                sys.exit("Set JUSTFIX_DATABASE_URL in .env, or use --fixture.")
            self._pg = psycopg2.connect(dsn, cursor_factory=psycopg2.extras.RealDictCursor)
            self._pg.set_session(readonly=True, autocommit=True)
        return self._pg

    def cypher(self, name: str, /, **params) -> list[dict]:
        db = os.environ.get("NEO4J_DATABASE")
        session = self._neo().session(database=db) if db else self._neo().session()
        with session as s:
            rows = [r.data() for r in s.run(Q[name], params)]
        self.recorded[name].extend(rows)
        return rows

    def sql(self, name: str, query: str, /, **params) -> list[dict]:
        with self._pgconn().cursor() as cur:
            cur.execute(query, params)
            rows = [dict(r) for r in cur.fetchall()]
        self.recorded[name].extend(rows)
        return rows

    def dump(self, path: str) -> None:
        with open(path, "w") as f:
            json.dump(self.recorded, f, indent=1, default=str)


_CAST = {"int": int, "float": float, "bool": lambda v: v in ("t", "true", "True")}


def _expand(spec):
    """A fixture section is a list of row dicts, or {"cols": "a,b:int", "rows": ["x|1", ...]} (compact)."""
    if isinstance(spec, list):
        return list(spec)
    cols = [c.split(":") + ["str"] for c in spec["cols"].split(",")]
    out = []
    for line in spec["rows"]:
        parts = line.split("|")
        row = {}
        for i, (name, typ, *_) in enumerate(cols):
            v = parts[i] if i < len(parts) else ""
            row[name] = None if v == "" else _CAST.get(typ, str)(v)
        out.append(row)
    return out


class FixtureBackend:
    """Replays saved query results (see --dump-fixture); no database needed.

    A section NAME may be followed by NAME+ holding more rows in the compact form (see _expand).
    Compact extras: hpd+ has one row per building (bbl, officer, corp); lot_graph+ lists landlord
    node ids that are looked up in landlord_nodes."""
    chunk_size = 10 ** 9

    def __init__(self, path: str):
        with open(path) as f:
            self.data = json.load(f)

    def _rows(self, name: str) -> list[dict]:
        rows = _expand(self.data.get(name, []))
        if name + "+" not in self.data:
            return rows
        extra = _expand(self.data[name + "+"])
        if name == "hpd":
            for r in extra:
                if r.get("officer"):
                    rows.append({"bbl": r["bbl"], "type": "HeadOfficer", "name": r["officer"]})
                if r.get("corp"):
                    rows.append({"bbl": r["bbl"], "type": "CorporateOwner", "name": r["corp"]})
            return rows
        if name == "lot_graph":
            nodes = {n["nodeId"]: n for n in _expand(self.data.get("landlord_nodes", []))}
            for r in extra:
                ids = [int(i) for i in (r.get("ids") or "").split(",") if i]
                rows.append({"bbl": r["bbl"], "pid": r["pid"],
                             "landlords": [{"nodeId": i, "name": nodes[i]["name"], "addr": nodes[i]["addr"]} for i in ids]})
            return rows
        return rows + extra

    def cypher(self, name: str, /, **params) -> list[dict]:
        return self._rows(name)

    def sql(self, name: str, query: str, /, **params) -> list[dict]:
        return self._rows(name)


def chunks(seq, n):
    seq = list(seq)
    for i in range(0, len(seq), n):
        yield seq[i:i + n]

# --------------------------------------------------------------------------- clustering


def dist_m(a, b):
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dl = math.radians(b["lon"] - a["lon"])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R * math.asin(math.sqrt(h))


def find_clusters(cands, rate, radius, min_n):
    """Clusters scored by their weakest building: [{pid, score, anchor, core, extra}], best first.

    Within each portfolio, take the anchor and the min_n - 1 other buildings within `radius` of it that
    make the lowest open Class C per unit among the three as high as possible; that minimum is the score.
    Take the best, remove its buildings (core and extras), repeat. Extras are the portfolio's other
    buildings within `radius` of the anchor whose own rate is above `rate`; they do not change the score.
    At the end each extra is given to the nearest anchor of its portfolio's kept clusters (within `radius`).
    Clusters not above `rate` (the district's overall open Class C per unit) are dropped."""
    sc = lambda b: b["openc"] / b["units"]
    by_pid = collections.defaultdict(list)
    for c in cands:
        by_pid[c["pid"]].append(c)
    found = []
    for pid, pool in by_pid.items():
        pool = list(pool)
        while True:
            top = None
            for a in pool:
                near = sorted((b for b in pool if b is not a and dist_m(a, b) <= radius),
                              key=lambda b: (-sc(b), -b["openc"], b["bbl"]))
                if len(near) < min_n - 1:
                    continue
                core = [a] + near[:min_n - 1]
                key = (min(map(sc, core)), sum(b["openc"] for b in core))
                if top is None or key > top[0]:
                    top = (key, a, core)
            if not top:
                break
            (score, _), a, core = top
            extra = [b for b in pool if b not in core and dist_m(a, b) <= radius and sc(b) > rate]
            found.append({"pid": pid, "score": score, "anchor": a, "core": core, "extra": extra})
            used = {b["bbl"] for b in core + extra}
            pool = [b for b in pool if b["bbl"] not in used]
    found = [f for f in found if f["score"] > rate]
    # An extra goes to the nearest anchor among its portfolio's clusters, not to whichever cluster was built first.
    for pid in {f["pid"] for f in found}:
        mine = [f for f in found if f["pid"] == pid]
        loose = [b for f in mine for b in f["extra"]]
        for f in mine:
            f["extra"] = []
        for b in loose:
            d, f = min(((dist_m(f["anchor"], b), f["anchor"]["bbl"], f) for f in mine), key=lambda t: t[:2])[::2]
            if d <= radius:
                f["extra"].append(b)
    found.sort(key=lambda f: (-f["score"], -sum(b["openc"] for b in f["core"]), f["pid"]))
    return found


def mst(points):
    """Prim's minimum spanning tree over {lat, lon} points -> list of index pairs."""
    n = len(points)
    if n < 2:
        return []
    in_tree, edges = {0}, []
    best = {j: (dist_m(points[0], points[j]), 0) for j in range(1, n)}
    while best:
        j = min(best, key=lambda k: best[k][0])
        edges.append((best[j][1], j))
        in_tree.add(j)
        del best[j]
        for k in best:
            d = dist_m(points[j], points[k])
            if d < best[k][0]:
                best[k] = (d, j)
    return edges

# --------------------------------------------------------------------------- ownership evidence


def short(t):
    return t.replace("CONNECTED_BY_", "")


def evidence(members, edges, db):
    """Describe how the Landlord nodes covering a cluster are linked in the graph."""
    nodes = {}
    for m in members:
        for x in m["landlords"]:
            nodes[x["nodeId"]] = x
    ids = sorted(nodes)
    n_b = len(members)
    if not ids:
        return {"strength": "none", "label": "No landlord node covers these buildings", "details": []}
    if len(ids) == 1:
        return {"strength": "single", "label": f"One landlord node covers all {n_b} buildings",
                "details": [f"{nodes[ids[0]]['name']} · {nodes[ids[0]].get('addr') or ''}"]}

    mine = [e for e in edges if e["a"] in nodes and e["b"] in nodes]
    parent = {i: i for i in ids}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for e in mine:
        parent[find(e["a"])] = find(e["b"])
    comps = collections.defaultdict(list)
    for i in ids:
        comps[find(i)].append(i)

    pair = collections.defaultdict(list)
    for e in mine:
        w = e.get("weight")
        pair[(e["a"], e["b"])].append(f"{short(e['type'])}" + (f" {w:g}" if isinstance(w, (int, float)) else ""))
    details = [f"{nodes[a]['name']} ({a}) ↔ {nodes[b]['name']} ({b}): {', '.join(t)}"
               for (a, b), t in sorted(pair.items())]

    if len(comps) == 1:
        types = sorted({short(e["type"]) for e in mine})
        # Are the nodes also connected using only name / deed / curated links (not address or Splink)?
        sp = {i: i for i in ids}

        def sfind(i):
            while sp[i] != i:
                sp[i] = sp[sp[i]]
                i = sp[i]
            return i
        for e in mine:
            if short(e["type"]) in ("NAME", "DEED", "CURATION"):
                sp[sfind(e["a"])] = sfind(e["b"])
        weak = len({sfind(i) for i in ids}) > 1
        return {"strength": "linked",
                "label": f"{len(ids)} landlord nodes, directly linked ({', '.join(types)})"
                         + ("; some links are address/Splink/company only" if weak else ""),
                "details": details}

    reps = [c[0] for c in comps.values()]
    base, via = reps[0], []
    for other in reps[1:]:
        rows = [r for r in db.cypher("path", a=base, b=other) if {r["a"], r["b"]} == {base, other}]
        if rows:
            r = rows[0]
            hops = " → ".join(f"{n['name']} ({n.get('addr') or '?'})" for n in r["nodes"])
            via.append(f"{r['hops']} hops via {hops}; links " + ", ".join(short(e["type"]) for e in r["edges"]))
        else:
            via.append(f"no path between {base} and {other}")
    return {"strength": "indirect",
            "label": f"{len(ids)} landlord nodes, no direct link; joined only through other nodes",
            "details": details + via}

# --------------------------------------------------------------------------- data assembly


def _round(coords, nd=5):
    """Round to ~1 m and drop repeated points; keeps the page small."""
    if coords and isinstance(coords[0], (int, float)):
        return [round(c, nd) for c in coords]
    out = [_round(c, nd) for c in coords]
    if out and isinstance(out[0][0], (int, float)):
        out = [pt for i, pt in enumerate(out) if i == 0 or pt != out[i - 1]]
    return out


def _points(coords):
    if coords and isinstance(coords[0], (int, float)):
        yield coords
    else:
        for c in coords:
            yield from _points(c)


def load_districts(path):
    """{assembly district number: GeoJSON Feature}; a file without AssemDist is taken as AD86."""
    with open(path) as f:
        gj = json.load(f)
    feats = gj["features"] if gj.get("type") == "FeatureCollection" else [gj]
    out = {}
    for ft in feats:
        ad = int((ft.get("properties") or {}).get("AssemDist") or 86)
        g = ft["geometry"]
        out[ad] = {"type": "Feature", "properties": {"ad": ad},
                   "geometry": {"type": g["type"], "coordinates": _round(g["coordinates"])}}
    return out


def borough_of(rows):
    """(majority borough, [other boroughs with 5%+ of the district's lots]) from SQL_BORO rows."""
    tot = sum(r["n"] for r in rows) or 1
    ranked = sorted(rows, key=lambda r: -r["n"])
    names = [(BOROUGHS.get(str(r["borocode"]).strip(), "?"), r["n"] / tot) for r in ranked]
    return names[0][0], [n for n, share in names[1:] if share >= 0.05]


def geom_bounds(geom):
    pts = list(_points(geom["coordinates"]))
    return [[min(p[0] for p in pts), min(p[1] for p in pts)], [max(p[0] for p in pts), max(p[1] for p in pts)]]


def title_name(s):
    return " ".join(w.capitalize() for w in (s or "").split())


def program_tests(l):
    """The program tests a building passes: {rs, afford, sevena, aep, erp, fin} -> bool. Any one qualifies it."""
    return {k: bool(l.get(k)) for k in ("rs", "afford", "sevena", "aep", "erp", "fin")}


def has_program(l):
    return any(program_tests(l).values())


def erp_only(l):
    """True if the building qualifies through the ERP test and no other (flagged as weakest in VERIFICATION.md)."""
    t = program_tests(l)
    return t["erp"] and not any(v for k, v in t.items() if k != "erp")


def basis_text(l):
    parts = []
    if l["rs"]:
        parts.append(f"Built {l['year']}, {l['rsunits']} of {l['units']} units rent stabilized (2024)")
    if l["afford"]:
        parts.append(f"DOF exemption: {l['programs']}")
    if l.get("sevena"):
        parts.append("Open HPD 7A (administrator) case")
    if l.get("aep"):
        parts.append("Active in HPD Alternative Enforcement Program")
    if l.get("erp"):
        parts.append(f"HPD emergency repair (ERP) work order, latest {l['erp']}")
    if l.get("fin"):
        parts.append(f"HPD-financed affordable housing (project start {l['fin']})")
    return "; ".join(parts)


def hdfc_held(db, bbls):
    """BBL -> {"exempt_hdfc", "hpd_owner_hdfc"} for buildings flagged by the HDFC test (others are left out)."""
    if isinstance(db, FixtureBackend) and "hdfc" not in db.data:
        sys.exit("--exclude-hdfc: this fixture has no 'hdfc' rows; re-dump it with --exclude-hdfc against the database")
    out = {}
    for part in chunks(bbls, db.chunk_size):
        for r in db.sql("hdfc", SQL_HDFC, bbls=part, pat=HDFC_PATTERN):
            if r.get("exempt_hdfc") or r.get("hpd_owner_hdfc"):
                out[r["bbl"]] = {"exempt_hdfc": bool(r.get("exempt_hdfc")), "hpd_owner_hdfc": bool(r.get("hpd_owner_hdfc"))}
    return out


def fetch(db, args, geom, label, meta=None):
    lots = db.sql("lots", SQL_LOTS, poly=json.dumps(geom), min_units=args.min_units,
                  recent_since=args.recent_since, erp_since=args.erp_since, codes=list(EXEMPT_CODES))
    for l in lots:
        l["sevena"] = bool(l.get("sevena"))
        l["prog"] = has_program(l)
    print(f"{label}: buildings with {args.min_units}+ units: {len(lots)}", file=sys.stderr)
    rate = sum(l["openc"] for l in lots) / max(1, sum(l["units"] for l in lots))   # the district's rate
    cands = [l for l in lots if l["pr"] >= args.cut and l["prog"]]
    print(f"District rate {rate:.2f} open Class C per unit; candidates with a program basis: {len(cands)}", file=sys.stderr)
    if getattr(args, "exclude_hdfc", False):      # optional test; the district rate above stays over all buildings
        held = hdfc_held(db, [c["bbl"] for c in cands])
        for c in cands:
            if c["bbl"] in held:
                c["hdfc"] = held[c["bbl"]]
        cands = [c for c in cands if c["bbl"] not in held]
        print(f"  held by an HDFC (excluded): {len(held)}; candidates left: {len(cands)}", file=sys.stderr)

    graph = {}
    for part in chunks([c["bbl"] for c in cands], db.chunk_size):
        for r in db.cypher("lot_graph", bbls=part):
            graph[r["bbl"]] = r
    kept = []
    for c in cands:
        g = graph.get(c["bbl"]) or {}
        if g.get("pid"):
            c["pid"], c["landlords"] = g["pid"], g.get("landlords") or []
            kept.append(c)
    print(f"  in a Watchline portfolio: {len(kept)}", file=sys.stderr)

    found = find_clusters(kept, rate, args.radius, args.min_cluster)
    total, seen = collections.Counter(f["pid"] for f in found), collections.Counter()
    cl = []
    for f in found:                       # one key per cluster; a portfolio with several is marked (a), (b)
        seen[f["pid"]] += 1
        f["name"] = f"{f['pid']} ({chr(96 + seen[f['pid']])})" if total[f["pid"]] > 1 else f["pid"]
        core = {b["bbl"] for b in f["core"]}
        cl += [dict(b, pid=f["name"], portfolio=f["pid"], core=int(b["bbl"] in core), anchor=int(b is f["anchor"]),
                    score=f["score"]) for b in f["core"] + f["extra"]]
    print(f"  clusters above the district rate: {len(found)} ({len(cl)} buildings)", file=sys.stderr)

    hpd = collections.defaultdict(dict)
    for part in chunks([c["bbl"] for c in cl], db.chunk_size):
        for r in db.sql("hpd", SQL_HPD, bbls=part):
            hpd[r["bbl"]][r["type"]] = r["name"]
    ids = sorted({x["nodeId"] for c in cl for x in c["landlords"]})
    edges = db.cypher("edges", ids=ids) if ids else []
    pids = sorted({c["portfolio"] for c in cl})
    pinfo = {r["pid"]: r["nLots"] for r in db.cypher("portfolio_info", pids=pids)} if pids else {}
    pinfo.update({c["pid"]: pinfo.get(c["portfolio"]) for c in cl})   # also by cluster key
    meta = meta or (db.sql("meta", SQL_META) or [{}])[0]
    boro = db.sql("boro", SQL_BORO, poly=json.dumps(geom))
    return {"lots": lots, "cl": cl, "ranked": rank_portfolios(cl), "hpd": hpd, "edges": edges, "pinfo": pinfo,
            "meta": meta, "boro": boro, "n_lots": meta.get("n_area") or len(lots), "rate": rate}

# --------------------------------------------------------------------------- map building


def rank_portfolios(cl):
    """Clusters, best first: [{pid, rank, ms, units, openc, score, score_mean}].

    pid is the cluster key (the portfolio id, plus (a), (b) when a portfolio has several). score is the
    weakest of the cluster's 3 core buildings' open Class C per unit; score_mean is the pooled rate of
    all its buildings (total open Class C / total units), shown for comparison.
    Ties go to more open Class C, then portfolioId."""
    g = collections.defaultdict(list)
    for c in cl:
        g[c["pid"]].append(c)
    out = []
    for pid, ms in g.items():
        units, openc = sum(m["units"] for m in ms), sum(m["openc"] for m in ms)
        out.append({"pid": pid, "ms": sorted(ms, key=lambda m: (-m["core"], -m["pu"])), "units": units, "openc": openc,
                    "score": ms[0]["score"], "score_mean": openc / units})
    out.sort(key=lambda p: (-p["score"], -p["openc"], p["pid"]))
    for i, p in enumerate(out, 1):
        p["rank"] = i
    return out


def _lab(hexcolor):
    """sRGB hex -> CIE Lab, for judging how different two colours look."""
    c = [int(hexcolor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    x = (0.4124 * c[0] + 0.3576 * c[1] + 0.1805 * c[2]) / 0.95047
    y = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    z = (0.0193 * c[0] + 0.1192 * c[1] + 0.9505 * c[2]) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = f(x), f(y), f(z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


_CANDIDATES = []
for _h in range(0, 360, 10):
    for _l, _s in ((0.35, 0.7), (0.45, 0.8), (0.55, 0.75), (0.65, 0.7)):
        _r, _g, _b = colorsys.hls_to_rgb(_h / 360, _l, _s)
        _CANDIDATES.append("#%02x%02x%02x" % (round(_r * 255), round(_g * 255), round(_b * 255)))


def make_colors(n, shared=()):
    """n portfolio colours: the hand-picked palette first, then each next colour is the candidate
    that looks most different (CIE Lab distance) from all colours already used. `shared` holds the
    positions of portfolios with several clusters, whose clusters are told apart from others by colour
    alone; a colour past the palette must also stay at least SHARED_GAP away from each of those."""
    out = list(PALETTE[:n])
    labs = [_lab(c) for c in out]
    shared_labs = [labs[i] for i in shared if i < len(out)]
    while len(out) < n:
        pool = [c for c in _CANDIDATES if c not in out]
        if len(out) not in shared:
            apart = [c for c in pool if all(math.dist(_lab(c), l) >= SHARED_GAP for l in shared_labs)]
            pool = apart or pool
        best = max(pool, key=lambda c: min(math.dist(_lab(c), l) for l in labs))
        out.append(best)
        labs.append(_lab(best))
        if len(out) - 1 in shared:
            shared_labs.append(labs[-1])
    return out


def build(data, db, args):
    hpd, ranked = data["hpd"], data["ranked"]
    port = {p["pid"]: p["ms"][0]["portfolio"] for p in ranked}
    order = list(dict.fromkeys(port.values()))                  # portfolios in order of their best cluster
    several = {pf for pf in order if sum(1 for v in port.values() if v == pf) > 1}
    pcol = dict(zip(order, make_colors(len(order), {i for i, pf in enumerate(order) if pf in several})))
    colors = {pid: pcol[pf] for pid, pf in port.items()}        # clusters of one portfolio share a colour

    points, lines, clusters = [], [], []
    for p in ranked:
        pid, ms, rank = p["pid"], p["ms"], p["rank"]
        for m in ms:
            h = hpd[m["bbl"]]
            points.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [m["lon"], m["lat"]]},
                           "properties": {
                               "bbl": m["bbl"], "address": title_name(m["address"]), "pid": pid, "portfolio": port[pid],
                               "color": colors[pid], "rank": rank, "core": m["core"],
                               "ppu": round(p["score"], 2), "ppu_mean": round(p["score_mean"], 2),
                               "units": m["units"], "year": m["year"], "openc": m["openc"], "recent": m["recent"],
                               "pu": m["pu"], "pctile": round(m["pr"] * 100, 1), "basis": basis_text(m),
                               "officer": title_name(h.get("HeadOfficer")), "owner": h.get("CorporateOwner") or "",
                               "nodes": sorted({f"{x['name']} (#{x['nodeId']})" for x in m["landlords"]})}})
        officers = collections.Counter(title_name(hpd[m["bbl"]].get("HeadOfficer")) for m in ms
                                       if hpd[m["bbl"]].get("HeadOfficer"))
        names = [n for n, _ in officers.most_common(2)]
        officer = ", ".join(names) + (f" +{len(officers) - 2}" if len(officers) > 2 else "")
        clusters.append({
            "pid": pid, "portfolio": port[pid], "rank": rank, "color": colors[pid], "n": len(ms), "city_lots": data["pinfo"].get(pid),
            "officer": officer or "(no HPD head officer)", "units": p["units"], "openc": p["openc"],
            "pu": round(p["score"], 2), "pu_mean": round(p["score_mean"], 2),
            "ev": evidence(ms, data["edges"], db),
            "bounds": [[min(m["lon"] for m in ms), min(m["lat"] for m in ms)],
                       [max(m["lon"] for m in ms), max(m["lat"] for m in ms)]]})
        for i, j in mst(ms):
            a, b = ms[i], ms[j]
            lines.append({"type": "Feature",
                          "geometry": {"type": "LineString",
                                       "coordinates": [[a["lon"], a["lat"]], [b["lon"], b["lat"]]]},
                          "properties": {"pid": pid, "portfolio": port[pid], "color": colors[pid], "rank": rank, "m": round(dist_m(a, b)), "core": 0}})
        anchor = next(m for m in ms if m["anchor"])
        for m in ms:                      # solid lines join the anchor to the other core buildings
            if m["core"] and m is not anchor:
                lines.append({"type": "Feature",
                              "geometry": {"type": "LineString",
                                           "coordinates": [[anchor["lon"], anchor["lat"]], [m["lon"], m["lat"]]]},
                              "properties": {"pid": pid, "portfolio": port[pid], "color": colors[pid], "rank": rank,
                                             "m": round(dist_m(anchor, m)), "core": 1}})

    # dotted links join clusters of one portfolio (nearest pair of buildings, shortest links first)
    for pf in order:
        cs = [p for p in ranked if port[p["pid"]] == pf]
        if len(cs) < 2:
            continue
        near = {}
        for i, p in enumerate(cs):
            for j in range(i + 1, len(cs)):
                near[i, j] = min(((dist_m(a, b), a, b) for a in p["ms"] for b in cs[j]["ms"]), key=lambda t: t[0])
        comp = list(range(len(cs)))
        for (i, j), (d, a, b) in sorted(near.items(), key=lambda kv: kv[1][0]):
            if comp[i] == comp[j]:
                continue
            comp = [comp[i] if c == comp[j] else c for c in comp]
            lines.append({"type": "Feature",
                          "geometry": {"type": "LineString",
                                       "coordinates": [[a["lon"], a["lat"]], [b["lon"], b["lat"]]]},
                          "properties": {"pid": cs[i]["pid"], "portfolio": pf, "color": colors[cs[i]["pid"]],
                                         "rank": max(cs[i]["rank"], cs[j]["rank"]), "m": round(d), "core": 2}})
    for c in clusters:
        c["same"] = [o["rank"] for o in clusters if o["portfolio"] == c["portfolio"] and o is not c]

    subs = {}
    for k in args.tops:
        shown = ranked[:k] if k else ranked
        subs[k] = (f"{sum(len(p['ms']) for p in shown)} buildings · {len(shown)} of {len(ranked)} clusters · "
                   f"{args.min_cluster} core buildings of one portfolio within {args.radius:g} m of a central one, "
                   f"each above the district rate ({data['rate']:.2f})")
    return {"points": points, "lines": lines, "clusters": clusters, "subs": subs}


# --------------------------------------------------------------------------- HTML

TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__PAGETITLE__</title>
<link href="https://cdn.jsdelivr.net/npm/maplibre-gl@4.7.1/dist/maplibre-gl.css" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/npm/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>
<style>
  :root{--ink:#1a2129;--soft:#5b6570;--line:#d9ddd6;--panel:#fff;}
  html,body{margin:0;height:100%;font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--ink);}
  #map{position:absolute;inset:0;}
  .card{position:absolute;top:12px;left:12px;bottom:12px;z-index:2;background:var(--panel);border:1px solid var(--line);
        border-radius:8px;box-shadow:0 2px 10px rgba(0,0,0,.12);width:350px;display:flex;flex-direction:column;overflow:hidden;}
  .card h1{font-size:.95rem;margin:0;padding:11px 14px;border-bottom:1px solid var(--line);}
  .card h1 small{display:block;color:var(--soft);font-weight:400;font-size:.72rem;margin-top:2px;}
  .toggle{display:flex;padding:10px 14px 4px;gap:8px;}
  .toggle button{flex:1;font:inherit;font-size:.78rem;padding:6px 4px;border:1px solid var(--line);
        background:#f6f7f4;color:var(--ink);border-radius:6px;cursor:pointer;}
  .toggle button.on{background:var(--ink);color:#fff;border-color:var(--ink);font-weight:600;}
  .lab{padding:8px 14px 0;font-size:.7rem;color:var(--soft);}
  .lab + .toggle{padding-top:4px;}
  .toggle select{flex:1;min-width:0;font:inherit;font-size:.85rem;padding:6px;border:1px solid var(--line);border-radius:6px;background:#fff;}
  .legend{padding:2px 14px 8px;overflow-y:auto;flex:1;overscroll-behavior:contain;}
  .listbar{display:none;}
  .legend .row{font-size:.78rem;margin:0;padding:8px 6px 8px 24px;position:relative;cursor:pointer;border-radius:6px;}
  .legend .row:hover{background:#f3f4f1;}
  .legend .dot{position:absolute;left:5px;top:11px;width:12px;height:12px;border-radius:50%;border:1px solid rgba(0,0,0,.35);}
  .legend .nm{font-weight:600;}
  .legend .sub{color:var(--soft);font-size:.72rem;}
  .legend .badge{display:inline-block;font-size:.66rem;padding:1px 6px;border-radius:9px;color:#fff;margin-top:2px;}
  .b-single{background:#15803d}.b-linked{background:#b45309}.b-indirect{background:#b23a2e}.b-none{background:#6b7280}
  .legend .det{display:none;color:var(--soft);font-size:.7rem;margin-top:3px;}
  .legend .row.open .det{display:block;}
  .scale{display:none;padding:2px 14px 6px;font-size:.72rem;color:var(--soft);}
  .scale i{display:inline-block;width:12px;height:12px;vertical-align:-2px;margin-right:4px;border:1px solid rgba(0,0,0,.25);}
  .note{padding:8px 14px 10px;font-size:.7rem;color:var(--soft);border-top:1px solid var(--line);max-height:30vh;overflow-y:auto;}
  .note summary{cursor:pointer;font-weight:600;color:var(--ink);margin-bottom:4px;}
  .home-btn{display:flex;align-items:center;justify-content:center;}
  .maplibregl-popup-content{font:13px/1.4 -apple-system,sans-serif;padding:9px 12px;border-radius:7px;box-shadow:0 2px 10px rgba(0,0,0,.18);}
  .isobar{margin:0 0 8px;padding:7px 10px;font-size:.75rem;background:#eef2ff;border:1px solid #c7d2fe;border-radius:6px;}
  .isobar button{margin-left:6px;font:inherit;font-size:.75rem;padding:2px 8px;border:1px solid var(--line);border-radius:5px;background:#fff;cursor:pointer;}
  .pp{color:#5b6570;font-family:ui-monospace,monospace;font-size:.72rem;}
  .tip .mrow{margin-top:4px;font-size:.78rem;color:var(--ink);}
  .tip .tag{background:#111827;color:#fff;font-size:.66rem;padding:1px 5px;border-radius:3px;}
  @media (max-width:700px){.card{width:auto;right:12px;bottom:auto;max-height:46vh;}}
  .panel-ctrl{display:none;}
  @media (max-width:700px){.panel-ctrl{display:block;} body.panel-hidden .card{display:none;}
    .maplibregl-ctrl-top-right{top:calc(46vh + 14px);} body.panel-hidden .maplibregl-ctrl-top-right{top:0;}
    .listbar{display:flex;justify-content:space-between;align-items:center;margin:8px 14px 2px;padding:8px 10px;
             font:inherit;font-size:.8rem;font-weight:600;color:var(--ink);background:#f6f7f4;border:1px solid var(--line);
             border-radius:6px;cursor:pointer;}
    .listbar span{font-weight:400;color:var(--soft);}
    body.list-open .card{max-height:calc(100% - 24px);}
    body.list-open .card .mapctl{display:none !important;}}
  .panel-ctrl button.on{background:#e8ece6;}
</style></head>
<body>
<div id="map"></div>
<div class="card">
  <h1>__TITLE__<small id="sub"></small></h1>
  <div class="lab mapctl">Borough, then Assembly district (number of buildings shown)</div>
  <div class="toggle mapctl"><select id="boro" onchange="setBorough(this.value)"></select></div>
  <div class="toggle mapctl" style="padding-top:0"><select id="ad" onchange="setDistrict(+this.value)"></select></div>
  <div class="lab mapctl" id="adnote" style="padding-top:2px"></div>
  <div class="lab">Show clusters, ranked by weakest building</div>
  <div class="toggle" id="tops"></div>
  <div class="lab mapctl">Color by</div>
  <div class="toggle mapctl">
    <button id="b-pf" onclick="setView('pf')">Cluster</button>
    <button id="b-pu" onclick="setView('pu')">Violations per unit</button>
  </div>
  <div class="scale mapctl" id="scale"><i style="background:#fde68a"></i>0.7 <i style="background:#f59e0b"></i>1.5 <i style="background:#dc2626"></i>2.5 <i style="background:#7f1d1d"></i>3.5+ open Class C per unit</div>
  <button type="button" class="listbar" id="listbar" onclick="toggleList()"></button>
  <div class="legend" id="legend"></div>
  <details class="note mapctl"><summary>About these data (inferences, not determinations)</summary>__NOTE__</details>
</div>
<script>
const DISTRICTS = __DISTRICTS__;   // {ad: {boundary, bounds, points, lines, clusters: [ranked...], subs: {top: text}}}
const TOPS = __TOPS__;             // portfolio counts offered; 0 = all
let D, ad;
const RECENT_SINCE = "__RECENT__";
let topN = __DEFAULT__;

function esc(s){return String(s==null?"":s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function isTrue(v){return v===true||v==="true";}
function asArr(v){if(Array.isArray(v))return v;try{return JSON.parse(v||"[]");}catch(e){return [];}}

const PU_COLOR = ["interpolate",["linear"],["get","pu"], 0.7,"#fde68a", 1.5,"#f59e0b", 2.5,"#dc2626", 3.5,"#7f1d1d"];
const SIZE = z => ["interpolate",["linear"],["get","units"], 6,z*0.55, 70,z*1.25];

const map = new maplibregl.Map({
  container: "map",
  style: {version: 8, sources: {"esribase": {"type": "raster", "tileSize": 256, "maxzoom": 16, "tiles": ["https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"], "attribution": "Tiles © Esri — Esri, HERE, Garmin, © OpenStreetMap contributors"}, "esriref": {"type": "raster", "tileSize": 256, "maxzoom": 16, "tiles": ["https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Reference/MapServer/tile/{z}/{y}/{x}"]}}, layers: [{"id": "esribase", "type": "raster", "source": "esribase"}, {"id": "esriref", "type": "raster", "source": "esriref"}]},
  center:[-73.905,40.857], zoom:13
});
map.addControl(new maplibregl.NavigationControl({showCompass:false}), "top-right");
map.addControl(new maplibregl.ScaleControl({unit:"imperial"}), "bottom-right");

function setView(v){
  document.getElementById("b-pf").classList.toggle("on", v==="pf");
  document.getElementById("b-pu").classList.toggle("on", v==="pu");
  document.getElementById("scale").style.display = v==="pu" ? "block" : "none";
  map.setPaintProperty("pts","circle-color", v==="pu" ? PU_COLOR : ["get","color"]);
}
const BORO_ORDER = ["Bronx","Brooklyn","Manhattan","Queens","Staten Island"];
function shown(d){return topN ? d.clusters.slice(0, topN) : d.clusters;}
function nBuildings(a){let n=0; shown(DISTRICTS[a]).forEach(c=>n+=c.n); return n;}
function fillDistricts(b){
  const ads = Object.keys(DISTRICTS).filter(a=>DISTRICTS[a].boro===b);
  document.getElementById("ad").innerHTML = ads.map(a=>`<option value="${a}"></option>`).join("");
  adLabels();
}
function adLabels(){
  document.querySelectorAll("#ad option").forEach(o=>{
    const d = DISTRICTS[o.value];
    o.textContent = `AD ${o.value}${d.also.length?"*":""} (${nBuildings(o.value)})${d.name?" · "+d.name:""}`;
  });
}
function setBorough(b){
  fillDistricts(b);
  const ads = [...document.querySelectorAll("#ad option")].map(o=>+o.value);
  setDistrict(ads.sort((x,y)=>nBuildings(y)-nBuildings(x) || x-y)[0], true);   // most clusters first
}
function setDistrict(a, fly){
  ad = a; D = DISTRICTS[a]; iso = null; sel = -1;
  const bs = document.getElementById("boro");
  if(bs.value !== D.boro || !document.getElementById("ad").options.length){bs.value = D.boro; fillDistricts(D.boro);}
  document.getElementById("ad").value = a;
  document.getElementById("adnote").textContent = D.also.length ? "* AD " + a + " also covers part of " + D.also.join(" and ") + "." : "";
  history.replaceState(null, "", "#ad=" + a);
  map.getSource("ad86").setData(D.boundary);
  map.getSource("lines").setData(D.lines);
  map.getSource("pts").setData(D.points);
  fitDistrict(fly?600:0);
  setTop(topN);
}
function filt(){   // what is on the map: the isolated portfolio, else the clusters within Top N
  return iso ? ["==",["get","portfolio"],iso] : (topN ? ["<=",["get","rank"],topN] : null);
}
function applyFilters(){
  const f = filt();
  map.setFilter("pts", f);
  map.setFilter("lines", f?["all",f,["==",["get","core"],0]]:["==",["get","core"],0]);
  const lf = f?["all",f,["==",["get","core"],2]]:["==",["get","core"],2];
  map.setFilter("links", lf); map.setFilter("links-halo", lf);
  map.setFilter("corelines", f?["all",f,["==",["get","core"],1]]:["==",["get","core"],1]);
  document.getElementById("sub").textContent = iso ? isoSub() : D.subs[topN];
}
function isoSub(){
  const cs = listed(), n = cs.reduce((a,c)=>a+c.n,0), below = cs.filter(c=>topN && c.rank>topN).length;
  return `Portfolio ${cs[0].portfolio} · ${cs.length} cluster${cs.length>1?"s":""} · ${n} buildings`
    + (below ? ` · ${below} below Top ${topN}` : "") + ". Select the row again, press Esc or use the home button to return.";
}
function setTop(k){
  topN = k;
  document.querySelectorAll("#tops button").forEach(b=>b.classList.toggle("on", +b.dataset.k===k));
  applyFilters();
  adLabels();
  renderLegend();
}
function listed(){return iso ? D.clusters.filter(c=>c.portfolio===iso) : shown(D);}
function toggleList(open){   // small screens: let the portfolio list fill the panel
  const on = document.body.classList.toggle("list-open", open);
  const n = listed().length;
  document.getElementById("listbar").innerHTML = on
    ? `Clusters (${n}) <span>&#9652; Back to map</span>`
    : `Clusters (${n}) <span>&#9662; Show list</span>`;
}
function sibs(c){   // the other clusters of this portfolio, as "#3" (with a note when below Top N)
  const rs = iso ? c.same : vis(c.same);
  return rs.map(r=>"#"+r+(topN && r>topN ? " (below Top "+topN+")" : "")).join(", ");
}
// A re-drawn list puts a new row under a cursor that has not moved, and the browser then reports a hover on it.
// Ignore a hover that arrives at the pointer position recorded when the list was drawn.
let lastXY = [-1,-1], frozenXY = null;
document.addEventListener("mousemove", e=>{lastXY = [e.clientX, e.clientY];}, true);
function hov(e, i){
  if(frozenXY && e.clientX === frozenXY[0] && e.clientY === frozenXY[1]) return;
  frozenXY = null; hi(i);
}
function renderLegend(){
  frozenXY = lastXY.slice();
  const cs = listed();
  toggleList(document.body.classList.contains("list-open"));   // refresh the count
  if(!cs.length){document.getElementById("legend").innerHTML = '<div class="sub" style="padding:10px 6px">No clusters in this district.</div>'; return;}
  const bar = iso ? `<div class="isobar">Only this portfolio is shown. <button type="button" onclick="resetView(true)">Show all clusters</button></div>` : "";
  document.getElementById("legend").innerHTML = bar + cs.map(c=>{
    const i = D.clusters.indexOf(c);
    const city = c.city_lots ? ` · ${c.city_lots} lots citywide` : "";
    const det = c.ev.details.map(d=>`<div>${esc(d)}</div>`).join("");
    return `<div class="row" data-i="${i}" onclick="pick(${i})" onmouseenter="hov(event,${i})" onmouseleave="hi(-1)">
      <span class="dot" style="background:${c.color}"></span>
      <span class="nm">#${c.rank} ${esc(c.pid)} · ${esc(c.officer)}</span><br>
      <span class="sub">${sibs(c) ? 'Same portfolio as '+sibs(c)+' (dotted line)<br>' : ''}${c.n>3 ? c.n+' buildings (3 core, '+(c.n-3)+' nearby)' : '3 core buildings'}${city}<br>${c.openc} open Class C on ${c.units} units: <b>${c.pu}</b> per unit in its weakest core building (whole cluster ${c.pu_mean})</span><br>
      <span class="badge b-${c.ev.strength}">${esc(c.ev.label)}</span>
      <div class="det">${det}</div></div>`;}).join("");
}
const vis = rs => rs.filter(r=>!topN || r<=topN);   // only the clusters shown
function hi(i){
  if(i < 0) i = iso ? -1 : sel;   // hover a legend row: emphasise that portfolio's buildings and lines, dim the rest
  const pid = i < 0 ? null : D.clusters[i].pid, is = ["==",["get","pid"],pid];
  map.setPaintProperty("pts","circle-opacity", pid ? ["case",is,["case",["==",["get","core"],1],1,0.7],0.15] : BASE_OP);
  map.setPaintProperty("pts","circle-stroke-width", pid ? ["case",is,["case",["==",["get","core"],1],1.6,1.1],1] : CORE_W);
  map.setPaintProperty("lines","line-opacity", pid ? ["case",is,0.8,0.08] : 0.55);
  map.setPaintProperty("corelines","line-opacity", pid ? ["case",is,1,0.1] : 0.95);
  map.setPaintProperty("links","line-opacity", pid ? ["case",["==",["get","portfolio"],D.clusters[i].portfolio],0.95,0.15] : 0.7);
  map.setPaintProperty("links-halo","line-opacity", pid ? ["case",["==",["get","portfolio"],D.clusters[i].portfolio],0.5,0.05] : 0.4);
  map.setPaintProperty("corelines","line-width", pid ? ["case",is,1.6,1] : 1);
}
const CORE_W=["case",["==",["get","core"],1],1,1], BASE_OP=["case",["==",["get","core"],1],0.95,0.55];
let sel = -1, iso = null;   // iso: the portfolio shown on its own after a cluster is picked
const NARROW = 700;   // same breakpoint as the CSS media query: the card becomes a top sheet
function pad(desk, m){
  // Map padding that keeps the fitted area clear of the card. Wide screens: the card is on the left
  // (desk). Narrow screens: the card is on top, so pad the top by its height (m on each side).
  let p = desk;
  if (innerWidth <= NARROW) {
    const card = document.querySelector(".card");
    const top = document.body.classList.contains("panel-hidden") ? m : card.offsetTop + card.offsetHeight + m;
    p = {top, bottom:m, left:m, right:m};
  }
  // MapLibre ignores a fit whose padding leaves no room; shrink the padding so at least 100 px remain.
  const c = map.getCanvas(), w = c.clientWidth, h = c.clientHeight, fit = (a, b, size) => {
    const over = a + b - (size - 100);
    return over > 0 ? [Math.max(0, a - over * a / (a + b)), Math.max(0, b - over * b / (a + b))] : [a, b];
  };
  const [l, r] = fit(p.left, p.right, w), [t, b] = fit(p.top, p.bottom, h);
  return {left:l, right:r, top:t, bottom:b};
}
function fitDistrict(duration){
  map.fitBounds(D.bounds,{padding:pad({top:40,bottom:40,left:400,right:40}, 20),duration});
}
function resetView(clearHighlight){   // whole-district view: show every cluster again, zoom out
  sel = -1; iso = null;
  applyFilters();
  renderLegend();
  hi(-1);
  fitDistrict(600);
}
function pick(i){   // click a legend row: show only that portfolio and zoom to the cluster; click it again to go back
  if(document.body.classList.contains("list-open")) toggleList(false);   // back to the map first
  const row = document.querySelector('.legend .row[data-i="'+i+'"]');
  if(row && row.classList.contains("open")){ resetView(false); return; }
  sel = i; iso = D.clusters[i].portfolio;
  applyFilters();
  renderLegend();
  const r = document.querySelector('.legend .row[data-i="'+i+'"]');
  if(r){ r.classList.add("open"); r.scrollIntoView({block:"nearest"}); }
  hi(-1);
  map.fitBounds(D.clusters[i].bounds,{padding:pad({top:90,bottom:90,left:420,right:90}, 40),maxZoom:17,duration:600});
}
class PanelControl {   // small screens only (CSS hides it on wide ones): hide the card to see the whole map
  onAdd(){
    const el = document.createElement("div");
    el.className = "maplibregl-ctrl maplibregl-ctrl-group panel-ctrl";
    el.innerHTML = '<button type="button" class="home-btn" title="Hide panel" aria-label="Hide panel">'
      + '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M3 3h5M3 3v5M17 3h-5M17 3v5M3 17h5M3 17v-5M17 17h-5M17 17v-5" '
      + 'fill="none" stroke="#333" stroke-width="1.8" stroke-linecap="round"/></svg></button>';
    const b = el.querySelector("button");
    b.onclick = () => {
      const hidden = document.body.classList.toggle("panel-hidden");
      b.title = hidden ? "Show panel" : "Hide panel";
      b.setAttribute("aria-label", b.title);
      b.classList.toggle("on", hidden);
    };
    return el;
  }
  onRemove(){}
}
class HomeControl {   // button under the zoom controls: back to the whole district
  onAdd(){
    const el = document.createElement("div");
    el.className = "maplibregl-ctrl maplibregl-ctrl-group";
    el.innerHTML = '<button type="button" class="home-btn" title="Show the whole district (Esc)" aria-label="Show the whole district">'
      + '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><path d="M3 10 10 3.5 17 10M5.5 8v8.5h3.5v-5h2v5h3.5V8" '
      + 'fill="none" stroke="#333" stroke-width="1.6" stroke-linejoin="round"/></svg></button>';
    el.querySelector("button").onclick = () => resetView(true);
    return el;
  }
  onRemove(){}
}
map.addControl(new HomeControl(), "top-right");
map.addControl(new PanelControl(), "top-right");
document.addEventListener("keydown", e=>{ if(e.key==="Escape" && D) resetView(true); });

map.on("load", ()=>{
  const EMPTY = {type:"FeatureCollection",features:[]};
  map.addSource("ad86",{type:"geojson",data:EMPTY});
  map.addLayer({id:"ad86-fill",type:"fill",source:"ad86",paint:{"fill-color":"#1d4ed8","fill-opacity":.05}});
  map.addLayer({id:"ad86-line",type:"line",source:"ad86",paint:{"line-color":"#1d4ed8","line-width":2,"line-dasharray":[3,2]}});
  map.addSource("lines",{type:"geojson",data:EMPTY});
  map.addLayer({id:"lines",type:"line",source:"lines",paint:{"line-color":["get","color"],"line-width":2,"line-opacity":.7,"line-dasharray":[2,1.5]}});
  map.addLayer({id:"corelines",type:"line",source:"lines",paint:{"line-color":["get","color"],"line-width":1,"line-opacity":.95}});
  map.addLayer({id:"links-halo",type:"line",source:"lines",layout:{"line-cap":"round"},paint:{"line-color":"#fff","line-width":3.5,"line-opacity":.4}});
  map.addLayer({id:"links",type:"line",source:"lines",layout:{"line-cap":"round"},paint:{"line-color":["get","color"],"line-width":1.5,"line-opacity":.7,"line-dasharray":[0.01,2.3]}});
  map.addSource("pts",{type:"geojson",data:EMPTY});
  map.addLayer({id:"pts",type:"circle",source:"pts",
    paint:{"circle-color":["get","color"],
           "circle-radius":["interpolate",["linear"],["zoom"], 12,SIZE(6), 17,SIZE(14)],
           "circle-stroke-width":CORE_W,"circle-stroke-color":["case",["==",["get","core"],1],"#fff","#fff"],"circle-opacity":BASE_OP}});
  document.getElementById("tops").innerHTML = TOPS.map(k=>`<button data-k="${k}" onclick="setTop(${k}); resetView(true)">${k ? "Top " + k : "All"}</button>`).join("");
  document.getElementById("boro").innerHTML = BORO_ORDER.filter(b=>Object.values(DISTRICTS).some(d=>d.boro===b))
    .map(b=>`<option>${b}</option>`).join("");
  const h = +(location.hash.match(/ad=(\d+)/)||[])[1];
  setView("pf"); setDistrict(DISTRICTS[h] ? h : __DEFAULTAD__);

  const tip = new maplibregl.Popup({closeButton:false, closeOnClick:false, offset:12, className:"tip", maxWidth:"320px"});
  map.on("mousemove","pts",e=>{
    map.getCanvas().style.cursor="pointer";
    const p = e.features[0].properties, nodes = asArr(p.nodes);
    const tag = ` <span class="tag">portfolio #${esc(p.rank)} in AD ${esc(ad)}</span>`;
    const yr = (p.year===null||p.year==="null"||p.year==="") ? "?" : p.year;
    tip.setLngLat(e.lngLat).setHTML(
      `<b>${esc(p.address)}</b>${tag}<br><span class="pp">BBL ${esc(p.bbl)}</span>`+
      `<div class="mrow">${esc(p.units)} res units · built ${esc(yr)}</div>`+
      `<div class="mrow"><b>${esc(p.openc)}</b> open Class C (${esc(p.pu)} per unit, percentile ${esc(p.pctile)} among this district's buildings with 6+ units)</div>`+
      `<div class="mrow">${esc(p.recent)} of them inspected since ${esc(RECENT_SINCE)}</div>`+
      `<div class="mrow">Program basis: ${esc(p.basis)||"?"}</div>`+
      `<div class="mrow">HPD head officer: ${esc(p.officer)||"?"}<br>HPD corporate owner: ${esc(p.owner)||"?"}</div>`+
      `<div class="mrow">Watchline portfolio: <b>${esc(p.pid)}</b>, ranked #${esc(p.rank)} in this district by open Class C per unit over its cluster buildings: <b>${esc(p.ppu)}</b> cluster score (weakest of its 3 core buildings), ${esc(p.ppu_mean)} for the cluster as a whole<br>Graph landlord node${nodes.length>1?"s":""}: ${nodes.map(esc).join("; ")}</div>`
    ).addTo(map);
  });
  map.on("mouseleave","pts",()=>{map.getCanvas().style.cursor=""; tip.remove();});
  window._mapReady = true;
});
window.mapIdle = () => new Promise(res => map.once("idle", res));
</script>
</body></html>
"""


def js_json(obj):
    return json.dumps(obj).replace("</", "<\\/")


def esc(s):
    return html.escape("" if s is None else str(s), quote=True)


def render(results, args):
    title = args.title or "Assembly districts: portfolio clusters with the most open Class C violations"
    as_of = args.as_of or datetime.date.today().isoformat()
    thru = results[0]["data"]["meta"].get("data_through")
    note = ("<b>These groupings are algorithmic inferences from public records — leads to verify, not "
            "determinations of legal ownership.</b> Generated " + esc(as_of) +
            (f"; HPD violations through {esc(thru)}" if thru else "") + ". "
            f"Buildings: {args.min_units}+ residential units; a building's score is its open Class C violations per unit. "
            "A cluster is 3 core buildings of one Watchline portfolio that pass the program test, within "
            f"{args.radius:g} m of a central building, chosen so the weakest of the three is as high as possible; "
            "the cluster is scored and ranked by that weakest building, so it reads: at least 3 buildings here are each "
            "this bad. Only clusters above the district's overall rate (total open Class C / total units, shown in the "
            "subtitle) are listed. Core buildings are joined to the central building by solid lines. Other buildings of "
            "the portfolio within the radius and above the district rate are shown fainter, joined by dashed lines; they do "
            "not change the score. A portfolio can appear more than once, marked (a), (b), in one colour, each joined to the nearest of the others by a thin faint dotted line, and \"Top N\" shows the N highest "
            "clusters. " "Program basis is built before 1974 with most units rent stabilized (2024 tax-bill counts) or a DOF "
            "exemption such as Article XI, 420-c or HDFC, an open HPD 7A case, active enrollment in the HPD Alternative "
            "Enforcement Program, a recent Emergency Repair Program work order, or HPD-financed affordable housing. Portfolios are the Watchline portfolioId from the "
            "JustFix knowledge graph; the badge shows how the Landlord nodes covering a cluster are linked "
            "(one node is strongest; ADDRESS, SPLINK or COMPANY links are weaker than a shared head officer). "
            + ("Buildings held by an HDFC (by DOF exemption name or HPD corporate owner name) are excluded. " if getattr(args, "exclude_hdfc", False) else "") +
            "Circle size is residential units. Base map © Esri.")
    districts = {}
    for r in results:
        b = r["built"]
        boro, also = borough_of(r["data"].get("boro") or [])
        districts[r["ad"]] = {"boro": boro, "also": also, "name": args.names.get(r["ad"], ""), "boundary": {"type": "FeatureCollection", "features": [r["feature"]]},
                              "bounds": geom_bounds(r["feature"]["geometry"]),
                              "points": {"type": "FeatureCollection", "features": b["points"]},
                              "lines": {"type": "FeatureCollection", "features": b["lines"]},
                              "clusters": b["clusters"], "subs": b["subs"]}
    default_ad = 86 if 86 in districts else results[0]["ad"]
    page = TEMPLATE
    for key, val in {"__PAGETITLE__": esc(title), "__TITLE__": esc(title), "__NOTE__": note,
                     "__RECENT__": esc(args.recent_since), "__DEFAULT__": str(args.default_top),
                     "__DEFAULTAD__": str(default_ad)}.items():
        page = page.replace(key, val)
    for key, val in {"__DISTRICTS__": districts, "__TOPS__": args.tops}.items():
        page = page.replace(key, js_json(val))
    return page

# --------------------------------------------------------------------------- snapshot


def _git_rev():
    try:
        import subprocess
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
        return r.stdout.strip() or None
    except OSError:
        return None


def snapshot(results, args):
    """Machine-readable record of a run: parameters plus, per district, each ranked portfolio's
    rank, score and cluster building BBLs (format 2). Compare two runs with scripts/diff_snapshots.py."""
    out = {"format": 2, "generated": datetime.date.today().isoformat(), "code_rev": _git_rev(),
           "data_through": results[0]["data"]["meta"].get("data_through"),
           "label": args.snapshot_label,
           "params": {"rule": "weakest-building", "cut": args.cut, "tops": args.tops, "radius": args.radius, "min_cluster": args.min_cluster,
                      "min_units": args.min_units, "recent_since": args.recent_since,
                      "fixture": bool(args.fixture), **({"exclude_hdfc": True} if getattr(args, "exclude_hdfc", False) else {})},
           "districts": {}}
    for r in results:
        out["districts"][str(r["ad"])] = {
            p["pid"]: {"rank": p["rank"], "score": round(p["score"], 4), "score_mean": round(p["score_mean"], 4),
                       "portfolio": p["ms"][0]["portfolio"], "core": sorted(m["bbl"] for m in p["ms"] if m["core"]),
                       "anchor": next((m["bbl"] for m in p["ms"] if m["anchor"]), None),
                       "bbls": sorted(m["bbl"] for m in p["ms"]), "units": p["units"], "open_c": p["openc"],
                       "nodes": sorted({x["nodeId"] for m in p["ms"] for x in m["landlords"]})}
            for p in r["data"]["ranked"]}
    return out


# --------------------------------------------------------------------------- main


def load_env(env_file: str | None) -> None:
    """Load credentials from a .env file (python-dotenv). Real environment variables win over the file."""
    try:
        from dotenv import find_dotenv, load_dotenv
    except ImportError:
        sys.exit("python-dotenv is required for live mode: uv add python-dotenv (or use --fixture)")
    if env_file:
        if not os.path.isfile(env_file):
            sys.exit(f"--env-file not found: {env_file}")
        path = env_file
    else:
        path = find_dotenv(usecwd=True) or str(ROOT / ".env")   # cwd and parents, then the project root
        if not os.path.isfile(path):
            sys.exit("No .env file found. Create one with NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD, "
                     "[NEO4J_DATABASE] and JUSTFIX_DATABASE_URL, or pass --env-file.")
    load_dotenv(path, override=False)
    print(f"Loaded credentials from {path}", file=sys.stderr)
    missing = [k for k in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD") if not os.environ.get(k)]
    if not pg_dsn():
        missing.append("JUSTFIX_DATABASE_URL")
    if missing:
        sys.exit(f"Missing in {path}: {', '.join(missing)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--boundary", default=str(ROOT / "data" / "boundary" / "all_ad.geojson"),
                    help="Assembly district boundaries, GeoJSON with an AssemDist property (NYC Dept of City Planning)")
    ap.add_argument("--names", default=str(ROOT / "artifacts" / "assembly-district-names.json"),
                    help='JSON map like {"AD86": "Fordham/Bedford Park"}; shown in the district pulldown (optional)')
    ap.add_argument("--districts", default="all",
                    help="comma-separated district numbers to include, e.g. 86,79 (default: all in the file; "
                         "--fixture supports only 86)")
    ap.add_argument("--cut", type=float, default=0.0,
                    help="optional pre-filter: violations-per-unit percentile a building must reach within its "
                         "district (0.5 = top 50%%; default 0, off: clusters are limited by the district rate instead)")
    ap.add_argument("--tops", default="10,20,all",
                    help="comma-separated numbers of ranked portfolios offered on the map; 'all' for every one "
                         "(default 10,20,all)")
    ap.add_argument("--default-top", dest="default_top", default="10",
                    help="option selected when the page opens (must be one of --tops; default 10)")
    ap.add_argument("--radius", type=float, default=400, help="cluster radius in metres (default 400)")
    ap.add_argument("--min-cluster", dest="min_cluster", type=int, default=3, help="buildings per cluster (default 3)")
    ap.add_argument("--min-units", dest="min_units", type=int, default=6, help="minimum residential units (default 6)")
    ap.add_argument("--recent-since", dest="recent_since", default="2024-12-01",
                    help="count violations inspected on/after this date as recent (default 2024-12-01)")
    ap.add_argument("--erp-since", dest="erp_since", default="2024-12-09",
                    help="count Emergency Repair Program work orders created on/after this date (default 2024-12-09)")
    ap.add_argument("--out", default=str(ROOT / "output" / "ad_clusters.html"))
    ap.add_argument("--title")
    ap.add_argument("--as-of", dest="as_of", help="date text for the footer (default: today)")
    ap.add_argument("--env-file", dest="env_file", help="path to the .env file (default: search from the current directory up, then the project root)")
    ap.add_argument("--exclude-hdfc", dest="exclude_hdfc", action="store_true",
                    help="optional test: drop buildings held by an HDFC (DOF exemption name or HPD corporate owner "
                         "name matches HDFC / housing development fund); off by default")
    ap.add_argument("--fixture", help="replay saved query results instead of connecting")
    ap.add_argument("--snapshot", help="also write a JSON snapshot of the clusters (for scripts/diff_snapshots.py)")
    ap.add_argument("--snapshot-label", dest="snapshot_label", default="",
                    help="free text stored in the snapshot, e.g. the portfolio pipeline version")
    ap.add_argument("--dump-fixture", help="save the query results used for this run")
    args = ap.parse_args(argv)
    args.names_path = args.names
    top_n = lambda s: 0 if s.strip().lower() == "all" else int(s)          # 0 = all portfolios
    args.tops = sorted({top_n(t) for t in args.tops.split(",") if t.strip()}, key=lambda k: k or 10 ** 9)
    args.default_top = top_n(args.default_top)
    if args.default_top not in args.tops:
        ap.error(f"--default-top must be one of --tops")
    if not 0 <= args.cut < 1:
        ap.error("--cut must be in [0, 1)")

    if not args.fixture:
        load_env(args.env_file)
    db = FixtureBackend(args.fixture) if args.fixture else LiveBackend()
    feats = load_districts(args.boundary)
    args.names = {}
    if args.names_path and os.path.isfile(args.names_path):
        args.names = {int(k.upper().removeprefix("AD")): v for k, v in json.load(open(args.names_path)).items()}
    wanted = sorted(feats) if args.districts == "all" else [int(x) for x in args.districts.split(",")]
    if args.fixture:
        wanted = [86]                                   # the saved fixture holds AD86 only
    missing = [a for a in wanted if a not in feats]
    if missing:
        sys.exit(f"Not in {args.boundary}: {missing}")
    if args.dump_fixture and len(wanted) > 1:
        sys.exit("--dump-fixture saves one district: add --districts 86")

    results, meta = [], None
    for ad in wanted:
        d = fetch(db, args, feats[ad]["geometry"], f"AD{ad}", meta)
        meta = d["meta"]
        results.append({"ad": ad, "data": d, "built": build(d, db, args), "feature": feats[ad]})
    page = render(results, args)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    if args.snapshot:
        Path(args.snapshot).parent.mkdir(parents=True, exist_ok=True)
        Path(args.snapshot).write_text(json.dumps(snapshot(results, args), indent=1) + "\n", encoding="utf-8")
        print(f"Wrote snapshot {args.snapshot}", file=sys.stderr)
    if args.dump_fixture and isinstance(db, LiveBackend):
        db.dump(args.dump_fixture)
    for r in results:
        b = r["built"]
        boro, also = borough_of(r["data"].get("boro") or [])
        ranked = r["data"]["ranked"]
        per_top = ", ".join(f"top {k}: {sum(len(p['ms']) for p in ranked[:k])} buildings" for k in args.tops if k)
        print(f"  AD{r['ad']} ({boro}{', also ' + '/'.join(also) if also else ''}): "
              f"{len(ranked)} clusters, {len(b['points'])} buildings ({per_top})", file=sys.stderr)
    print(f"Wrote {out} ({len(wanted)} districts, {len(page) / 1e6:.1f} MB)", file=sys.stderr)


if __name__ == "__main__":
    main()
