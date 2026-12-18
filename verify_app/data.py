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


def cluster_row(c):
    """List-row view of a cluster. Rates stay exact in `score_frac`; `score` is rounded for display."""
    return {"pid": c["pid"], "rank": c["rank"], "score": round(c["score"], 2),
            "buildings": len(c["bbls"]), "units": c["units"], "open_c": c["open_c"]}


def list_payload(snap, district, rate, rate_note):
    return {
        "district": int(district),
        "snapshot": {"generated": snap.get("generated"), "data_through": snap.get("data_through"),
                     "label": snap.get("label")},
        "rate": None if rate is None else {"num": rate.numerator, "den": rate.denominator,
                                           "display": round(float(rate), 2)},
        "rate_note": rate_note,
        "clusters": [cluster_row(c) for c in district_clusters(snap, district)],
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
