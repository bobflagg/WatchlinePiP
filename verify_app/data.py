"""Snapshot loading and district rate. Works offline: no credentials, no network."""
import json
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SNAPSHOT = ROOT / "data" / "snapshots" / "ad86.json"
# Saved query results holding every 6+ unit building in AD86 (written by map.py --dump-fixture).
DEFAULT_FIXTURE = ROOT / "data" / "fixtures" / "ad86_clusters.json"
MIN_UNITS = 6


def load_snapshot(path=DEFAULT_SNAPSHOT):
    with open(path) as f:
        snap = json.load(f)
    if snap.get("format", 1) < 2:
        raise ValueError(f"{path}: format-1 snapshots are not supported (need format 2, a ranked snapshot)")
    return snap


def district_clusters(snap, district):
    """Clusters of one district, best rank first. Each is the snapshot entry plus its `pid`."""
    d = snap["districts"].get(str(district), {})
    out = [{"pid": pid, **c} for pid, c in d.items()]
    out.sort(key=lambda c: c["rank"])
    return out


def district_rate(lots):
    """Total open Class C / total units over all 6+ unit buildings, as an exact Fraction (or None)."""
    lots = [l for l in lots if (l.get("units") or 0) >= MIN_UNITS]
    units = sum(l["units"] for l in lots)
    return Fraction(sum(l["openc"] for l in lots), units) if units else None


def load_district_rate(path=DEFAULT_FIXTURE):
    """(rate, note). The rate comes from the saved AD86 fixture; returns (None, reason) if unavailable."""
    try:
        with open(path) as f:
            lots = json.load(f)["lots"]
    except (OSError, ValueError, KeyError) as e:
        return None, f"district rate not available: {type(e).__name__} reading {Path(path).name}"
    return district_rate(lots), f"from {Path(path).name} ({len(lots)} buildings)"


# Ownership-link tiers, weakest first (VERIFICATION.md "Ownership"); the review queue works these first.
TIERS = {
    "unknown": (0, "Link evidence not available"),
    "incomplete": (0, "Not every building has a Landlord node in the saved graph data"),
    "indirect": (1, "Landlord nodes joined only through other nodes"),
    "address": (2, "Shared business address only"),
    "company": (3, "Company link needed (weaker than Splink)"),
    "splink": (4, "Probabilistic Splink match needed"),
    "name": (5, "Linked by name, deed or curation"),
    "single": (6, "One Landlord node covers all buildings"),
}
STRONG_EDGES = ("NAME", "DEED", "CURATION")
BAND_SIZE, TOP_N = 10, 20


def _components(ids, edges, types):
    parent = {i: i for i in ids}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for e in edges:
        if e["type"].replace("CONNECTED_BY_", "") in types:
            parent[find(e["a"])] = find(e["b"])
    return len({find(i) for i in ids})


def ownership_tier(landlords_by_bbl, edges):
    """Weakest-link tier of a cluster from the Landlord nodes covering its buildings and the edges between them.

    `landlords_by_bbl` is a list of per-building lists of {"nodeId": ...}; `edges` are {"a","b","type"} rows.
    A cluster is only as strong as the weakest kind of link needed to connect all of its nodes."""
    if not landlords_by_bbl:
        return "unknown"
    if any(not ls for ls in landlords_by_bbl):
        return "incomplete"
    ids = sorted({x["nodeId"] for ls in landlords_by_bbl for x in ls})
    if len(ids) == 1:
        return "single"
    mine = [e for e in edges if e["a"] in ids and e["b"] in ids]
    if _components(ids, mine, STRONG_EDGES) == 1:
        return "name"
    if _components(ids, mine, STRONG_EDGES + ("SPLINK",)) == 1:
        return "splink"
    if _components(ids, mine, STRONG_EDGES + ("SPLINK", "COMPANY")) == 1:
        return "company"
    if _components(ids, mine, STRONG_EDGES + ("SPLINK", "COMPANY", "ADDRESS")) == 1:
        return "address"
    return "indirect"


GAP_TEXT = {
    "erp_only": "Qualifies only through ERP (a broad test): treat as weakest.",
    "rent_stab": "Rent-stabilization basis uses 2024 tax-bill unit counts, not DHCR registrations.",
    "rs_over_units": "Rent-stabilized unit count is higher than the PLUTO unit count; check it.",
}


def building_gaps(l):
    """Data-gap keys that apply to one saved building (a dict from the fixture). Only what the data can tell:
    the AEP address mismatch and the missing 7A cases cannot be pinned to a building and stay general notes."""
    m = wl_map()
    keys = []
    if m.erp_only(l):
        keys.append("erp_only")
    if l.get("rs"):
        keys.append("rent_stab")
        if (l.get("rsunits") or 0) > (l.get("units") or 0):
            keys.append("rs_over_units")
    return keys


def cluster_gaps(bbls, fx):
    """{gap key: number of the cluster's buildings it applies to}, or None without saved building data."""
    if fx is None:
        return None
    out = {k: 0 for k in GAP_TEXT}
    for b in bbls:
        for k in building_gaps(fx.lots[b]) if b in fx.lots else ():
            out[k] += 1
    return out


def band(rank):
    """1 for ranks 1 to 10, 2 for 11 to 20, 3 for the rest."""
    return 1 if rank <= BAND_SIZE else 2 if rank <= TOP_N else 3


def queue(snap, district, fx=None):
    """Clusters in review order: rank band first (1-10, 11-20, rest), then weakest ownership link, then rank.

    Each item is the snapshot entry plus `pid`, `band`, `tier` (key or None), `tier_label`, `position`.
    Without a fixture the tier is None and the order is plain rank order."""
    out = []
    for c in district_clusters(snap, district):
        tier = None
        if fx is not None:
            members = [(fx.graph.get(b) or {}).get("landlords") or [] for b in c["bbls"]]
            tier = ownership_tier(members, fx.edges)
        out.append({**c, "band": band(c["rank"]), "tier": tier, "gaps": cluster_gaps(c["bbls"], fx),
                    "tier_label": TIERS[tier][1] if tier else "Link evidence not available (no saved graph data)"})
    out.sort(key=lambda c: (c["band"], TIERS[c["tier"]][0] if c["tier"] else 0, c["rank"]))
    for i, c in enumerate(out, 1):
        c["position"] = i
    return out


def cluster_row(c):
    """List-row view of a cluster. Rates stay exact in `score_frac`; `score` is rounded for display."""
    row = {"pid": c["pid"], "rank": c["rank"], "score": round(c["score"], 2),
           "buildings": len(c["bbls"]), "units": c["units"], "open_c": c["open_c"]}
    for k in ("position", "band", "tier", "tier_label", "gaps"):
        if k in c:
            row[k] = c[k]
    return row


def list_payload(snap, district, rate, rate_note, fx=None):
    return {
        "district": int(district),
        "snapshot": {"generated": snap.get("generated"), "data_through": snap.get("data_through"),
                     "label": snap.get("label")},
        "rate": None if rate is None else {"num": rate.numerator, "den": rate.denominator,
                                           "display": round(float(rate), 2)},
        "rate_note": rate_note,
        "gaps_general": GAPS,
        "gap_text": GAP_TEXT,
        "order_note": "Review order: ranks 1-10, then 11-20, then the rest; within each, weakest ownership link first, then rank.",
        "clusters": [cluster_row(c) for c in queue(snap, district, fx)],
    }


# --------------------------------------------------------------------------- cluster detail

import importlib.util
import sys

BOUNDARY = ROOT / "data" / "boundary" / "ad86.geojson"
RADIUS_M = 400
_map = None


def wl_map():
    """scripts/map.py as a module (its program test, distance and evidence logic are reused, not copied)."""
    global _map
    if _map is None:
        spec = importlib.util.spec_from_file_location("watchline_map", ROOT / "scripts" / "map.py")
        m = importlib.util.module_from_spec(spec)
        sys.modules["watchline_map"] = m
        spec.loader.exec_module(m)
        _map = m
    return _map


def frac(f):
    return None if f is None else {"num": f.numerator, "den": f.denominator, "display": round(float(f), 2)}


def _in_ring(x, y, ring):
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def in_geometry(lon, lat, geom):
    """Point in a GeoJSON Polygon/MultiPolygon (holes respected)."""
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    return any(_in_ring(lon, lat, p[0]) and not any(_in_ring(lon, lat, h) for h in p[1:]) for p in polys)


class Fixture:
    """Saved AD86 query results: buildings, HPD names, Landlord nodes and links. Offline."""

    def __init__(self, path=DEFAULT_FIXTURE):
        m = wl_map()
        self.backend = m.FixtureBackend(str(path))
        d = self.backend.data
        self.lots = {l["bbl"]: l for l in d["lots"]}
        self.graph = {r["bbl"]: r for r in self.backend._rows("lot_graph")}
        self.hpd = {}
        for r in self.backend._rows("hpd"):
            self.hpd.setdefault(r["bbl"], {})[r["type"]] = r["name"]
        self.edges = self.backend._rows("edges")
        self.dumped = d.get("_about", "")

    def rate(self):
        return district_rate(list(self.lots.values()))


def load_fixture(path=DEFAULT_FIXTURE):
    try:
        return Fixture(path), None
    except (OSError, ValueError, KeyError) as e:
        return None, f"saved building data not available: {type(e).__name__} reading {Path(path).name}"


def boro_block_lot(bbl):
    return bbl[0], bbl[1:6].lstrip("0"), bbl[6:].lstrip("0")


OPEN_DATA = "https://data.cityofnewyork.us/resource/wvxf-dwi5.json"


def hpd_building_ids(bbls, opener=None, timeout=15):
    """({bbl: [HPD building ids]}, error). One public Open Data query on block/lot only; fails soft.

    HPD Online building pages are /hpdonline/building/<id>/overview, and <id> is `buildingid` in wvxf-dwi5."""
    import urllib.parse, urllib.request
    if not bbls:
        return {}, None
    parts = []
    for b in bbls:
        boro, block, lot = boro_block_lot(b)
        parts.append(f"(boroid='{boro}' AND block='{block}' AND lot='{lot}')")
    q = urllib.parse.urlencode({"$select": "boroid,block,lot,buildingid", "$group": "boroid,block,lot,buildingid",
                                "$where": " OR ".join(parts), "$limit": "5000"})
    try:
        with (opener or urllib.request.urlopen)(f"{OPEN_DATA}?{q}", timeout=timeout) as r:
            rows = json.loads(r.read())
    except Exception as e:                      # offline, timeout, bad JSON: the page still works
        return {}, f"HPD building ids not available ({type(e).__name__}); using HPD Online search"
    out = {}
    for r in rows:
        bbl = f"{r['boroid']}{int(r['block']):05d}{int(r['lot']):04d}"
        out.setdefault(bbl, []).append(r["buildingid"])
    return {k: sorted(set(v)) for k, v in out.items()}, None


def links(bbl, address, building_ids=()):
    boro, block, lot = boro_block_lot(bbl)
    street = (address or "").strip().lower()
    q = f"boroid={boro}&block={block}&lot={lot}"
    hpd = [{"name": "HPD Online" + (f" (building {i})" if len(building_ids) > 1 else ""),
            "url": f"https://hpdonline.nyc.gov/hpdonline/building/{i}/overview", "hint": f"building id {i}"}
           for i in building_ids] or [
        {"name": "HPD Online", "url": "https://hpdonline.nyc.gov/", "hint": f"search by address or BBL {bbl}"}]
    return hpd + [
        {"name": "Open Data wvxf-dwi5 (open Class C count)",
         "url": f"https://data.cityofnewyork.us/resource/wvxf-dwi5.json?$select=count(*)&{q}&class=C&violationstatus=Open",
         "hint": "live count; ours is a snapshot through the data-through date"},
        {"name": "Open Data wvxf-dwi5 (rows)",
         "url": f"https://data.cityofnewyork.us/resource/wvxf-dwi5.json?{q}&class=C&violationstatus=Open&$limit=200",
         "hint": "inspection dates, for the share inspected before 2022"},
        {"name": "ZoLa", "url": f"https://zola.planning.nyc.gov/l/lot/{boro}/{block}/{lot}", "hint": "units, year built, district"},
        {"name": "Who Owns What", "url": "https://whoownswhat.justfix.org/", "hint": f"search {street.title()}" if street else "search by address"},
        {"name": "ACRIS", "url": f"https://a836-acris.nyc.gov/bblsearch/bblsearch.asp?borough={boro}&block={block}&lot={lot}",
         "hint": "deeds, mortgages, signatories"},
    ]


GAPS = [
    "32 of 250 AEP addresses did not match a PLUTO address (mostly spelling), so AEP can be missed.",
    "ERP counts any work order since 2024-12-09 and is broad; ERP-only buildings are flagged as weakest.",
    "Saved building data has no 7A cases, so 'Open 7A' never shows here.",
    "Rent stabilization uses 2024 tax-bill unit counts, not DHCR registrations; it can exceed the PLUTO unit count.",
]
PROGRAM_LABELS = {
    "rs": "Pre-1974 and >50% rent stabilized (2024 tax bills)",
    "afford": "DOF exemption (Art. XI, 420-c, Mitchell-Lama, NYCHA, UDAAP, HDFC)",
    "sevena": "Open HPD 7A case",
    "aep": "HPD Alternative Enforcement Program list",
    "erp": "HPD emergency repair (ERP) work order since 2024-12-09",
    "fin": "HPD-financed affordable housing",
}


def cluster_detail(snap, district, pid, fx, rate, unavailable=None, hpd_ids=None):
    """Everything the cluster page shows. Rates are exact fractions; `display` values are rounded."""
    cs = district_clusters(snap, district)
    c = next((x for x in cs if x["pid"] == pid), None)
    if c is None:
        return None
    hpd_ids = hpd_ids or {}
    out = {"district": int(district), "pid": pid, "rank": c["rank"], "gaps": GAPS,
           "snapshot": {"generated": snap.get("generated"), "data_through": snap.get("data_through"),
                        "rule": (snap.get("params") or {}).get("rule")},
           "district_rate": frac(rate), "unavailable": unavailable,
           "cluster": {"score": c["score"], "pooled": c.get("score_mean"), "units": c["units"], "open_c": c["open_c"],
                       "n": len(c["bbls"])}}
    # rank neighbours, to check the order
    i = cs.index(c)
    out["rank_context"] = [{"rank": x["rank"], "pid": x["pid"], "score": x["score"], "this": x is c}
                           for x in cs[max(0, i - 1): i + 2]]
    out["rank_order_ok"] = all(a["score"] >= b["score"] for a, b in zip(cs, cs[1:]))
    core = set(c.get("core") or [])
    anchor = c.get("anchor")
    out["core_known"] = bool(core and anchor)
    if fx is None:
        out["buildings"] = [{"bbl": b, "role": "core" if b in core else "extra", "links": links(b, "", hpd_ids.get(b, ()))} for b in c["bbls"]]
        return out

    m = wl_map()
    bs = []
    A = fx.lots.get(anchor) if anchor else None
    geom = m.load_districts(BOUNDARY).get(int(district), {}).get("geometry") if BOUNDARY.is_file() else None
    for bbl in c["bbls"]:
        l = fx.lots.get(bbl)
        if l is None:
            bs.append({"bbl": bbl, "missing": True, "role": "core" if bbl in core else "extra", "links": links(bbl, "", hpd_ids.get(bbl, ()))})
            continue
        r = Fraction(l["openc"], l["units"]) if l["units"] else None
        tests = m.program_tests(l)
        d = m.dist_m(A, l) if A else None
        h = fx.hpd.get(bbl, {})
        bs.append({
            "bbl": bbl, "address": m.title_name(l["address"]), "role": "anchor" if bbl == anchor else ("core" if bbl in core else "extra"),
            "units": l["units"], "year": l["year"], "open_c": l["openc"], "rate": frac(r),
            "above_rate": None if r is None or rate is None else r > rate,
            "tests": {k: {"label": PROGRAM_LABELS[k], "yes": v} for k, v in tests.items()},
            "basis": m.basis_text(l), "erp_only": bool(m.erp_only(l)), "has_program": bool(m.has_program(l)),
            "gap_flags": [{"key": k, "text": GAP_TEXT[k]} for k in building_gaps(l)],
            "rs_units": l.get("rsunits"), "programs": l.get("programs"), "aep": l.get("aep"), "erp": l.get("erp"), "fin": l.get("fin"),
            "dist_m": None if d is None else round(d), "within_radius": None if d is None else d <= RADIUS_M,
            "in_district": None if geom is None else in_geometry(l["lon"], l["lat"], geom),
            "officer": m.title_name(h.get("HeadOfficer")) if h.get("HeadOfficer") else None,
            "corporate_owner": h.get("CorporateOwner"),
            "landlords": (fx.graph.get(bbl) or {}).get("landlords") or [],
            "links": links(bbl, m.title_name(l["address"]), hpd_ids.get(bbl, ())),
        })
    out["buildings"] = bs
    out["buildings"].sort(key=lambda b: ({"anchor": 0, "core": 1, "extra": 2}[b["role"]], b["bbl"]))
    # score arithmetic: the weakest core building (exact fractions)
    corebs = [b for b in bs if b["role"] in ("anchor", "core") and b.get("rate")]
    if corebs:
        wk = min(corebs, key=lambda b: Fraction(b["rate"]["num"], b["rate"]["den"]))
        wf = Fraction(wk["rate"]["num"], wk["rate"]["den"])
        out["score_check"] = {"weakest_bbl": wk["bbl"], "weakest_address": wk["address"], "open_c": wk["open_c"],
                              "units": wk["units"], "rate": frac(wf), "snapshot_score": c["score"],
                              "matches": abs(float(wf) - c["score"]) < 5e-5,
                              "above_district_rate": None if rate is None else wf > rate}
    # ownership evidence over the whole cluster, with map.py's own description
    members = [{"landlords": (fx.graph.get(b["bbl"]) or {}).get("landlords") or []} for b in bs if not b.get("missing")]
    try:
        out["ownership"] = m.evidence(members, fx.edges, fx.backend)
    except Exception as e:                      # saved path rows may not cover this cluster
        out["ownership"] = {"strength": "unknown", "label": f"link evidence not available ({type(e).__name__})", "details": []}
    return out
