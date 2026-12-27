import json, tempfile, threading, unittest, urllib.error, urllib.request
from fractions import Fraction
from pathlib import Path

from verify_app import data, server

SNAP = {"format": 2, "generated": "2026-12-10", "data_through": "2026-11-26", "label": "x",
        "districts": {"86": {
            "b-1": {"rank": 2, "score": 1.5, "score_mean": 1.6, "bbls": ["1", "2", "3"], "units": 30, "open_c": 40, "nodes": [1]},
            "a-1": {"rank": 1, "score": 2.3636, "score_mean": 3.7716, "bbls": ["4", "5", "6"], "units": 162, "open_c": 611, "nodes": [2]}}}}
LOTS = [{"units": 10, "openc": 5}, {"units": 5, "openc": 99}, {"units": 20, "openc": 10}]


def _ll(*ids):
    return [{"nodeId": i} for i in ids]


def _e(a, b, t):
    return {"a": a, "b": b, "type": "CONNECTED_BY_" + t}


class Queue(unittest.TestCase):
    def test_tiers(self):
        t = data.ownership_tier
        self.assertEqual(t([_ll(1), _ll(1)], []), "single")
        self.assertEqual(t([_ll(1), _ll(2)], [_e(1, 2, "NAME")]), "name")
        self.assertEqual(t([_ll(1), _ll(2)], [_e(1, 2, "SPLINK"), _e(1, 2, "NAME")]), "name")
        self.assertEqual(t([_ll(1), _ll(2)], [_e(1, 2, "SPLINK")]), "splink")
        self.assertEqual(t([_ll(1), _ll(2)], [_e(1, 2, "COMPANY")]), "company")
        self.assertEqual(t([_ll(1), _ll(2)], [_e(1, 2, "COMPANY"), _e(1, 2, "SPLINK")]), "splink")
        self.assertEqual(t([_ll(1), _ll(2), _ll(3)], [_e(1, 2, "SPLINK"), _e(2, 3, "COMPANY")]), "company")
        self.assertEqual(t([_ll(1), _ll(2)], [_e(1, 2, "ADDRESS")]), "address")
        self.assertEqual(t([_ll(1), _ll(2), _ll(3)], [_e(1, 2, "COMPANY"), _e(2, 3, "ADDRESS")]), "address")
        self.assertEqual(t([_ll(1), _ll(2), _ll(3)], [_e(1, 2, "NAME"), _e(2, 3, "ADDRESS")]), "address")
        self.assertEqual(t([_ll(1), _ll(2)], []), "indirect")
        self.assertEqual(t([_ll(1), []], []), "incomplete")
        self.assertEqual(t([], []), "unknown")

    def test_edges_outside_the_cluster_are_ignored(self):
        self.assertEqual(data.ownership_tier([_ll(1), _ll(2)], [_e(1, 9, "NAME"), _e(9, 2, "NAME")]), "indirect")

    def _snap(self, n=22):
        return {"districts": {"86": {f"p{r}": {"rank": r, "score": 3 - r / 10, "bbls": [f"b{r}"], "units": 6, "open_c": 1}
                                     for r in range(1, n + 1)}}}

    def test_bands_then_weakest_first_then_rank(self):
        snap = self._snap()
        # clusters p1..p22 have one building each: single node each, except p4 and p15 which have none (incomplete)
        class F:
            edges = []
            lots = {}
            graph = {f"b{r}": {"landlords": [] if r in (4, 15) else _ll(r)} for r in range(1, 23)}
        q = data.queue(snap, 86, F)
        order = [c["pid"] for c in q]
        self.assertEqual(order[:10], ["p4"] + [f"p{r}" for r in (1, 2, 3, 5, 6, 7, 8, 9, 10)])
        self.assertEqual(order[10:20], ["p15"] + [f"p{r}" for r in (11, 12, 13, 14, 16, 17, 18, 19, 20)])
        self.assertEqual(order[20:], ["p21", "p22"])
        self.assertEqual([c["band"] for c in q][:1] + [q[10]["band"], q[20]["band"]], [1, 2, 3])
        self.assertEqual([c["position"] for c in q], list(range(1, 23)))

    def test_without_graph_data_order_is_rank(self):
        q = data.queue(self._snap(), 86, None)
        self.assertEqual([c["rank"] for c in q], list(range(1, 23)))
        self.assertTrue(all(c["tier"] is None and "not available" in c["tier_label"] for c in q))

    def test_ties_keep_rank_order(self):
        class F:
            edges = []
            lots = {}
            graph = {f"b{r}": {"landlords": _ll(r)} for r in range(1, 23)}
        self.assertEqual([c["rank"] for c in data.queue(self._snap(), 86, F)], list(range(1, 23)))


class Gaps(unittest.TestCase):
    BASE = {"rs": False, "afford": False, "sevena": False, "aep": None, "erp": None, "fin": None, "units": 10, "rsunits": None}

    def test_building_gap_flags(self):
        g = data.building_gaps
        self.assertEqual(g(dict(self.BASE)), [])
        self.assertEqual(g(dict(self.BASE, erp="2025-09-04")), ["erp_only"])
        self.assertEqual(g(dict(self.BASE, erp="2025-09-04", aep="x")), [])          # another basis: not ERP-only
        self.assertEqual(g(dict(self.BASE, rs=True, rsunits=8)), ["rent_stab"])
        self.assertEqual(g(dict(self.BASE, rs=True, rsunits=12)), ["rent_stab", "rs_over_units"])

    def test_cluster_counts_and_no_fixture(self):
        class FX:
            lots = {"1": dict(Gaps.BASE, erp="2025-09-04"), "2": dict(Gaps.BASE, rs=True, rsunits=12), "3": dict(Gaps.BASE, rs=True, rsunits=6)}
        self.assertEqual(data.cluster_gaps(["1", "2", "3", "missing"], FX),
                         {"erp_only": 1, "rent_stab": 2, "rs_over_units": 1})
        self.assertIsNone(data.cluster_gaps(["1"], None))

    def test_payload_carries_general_gaps_and_per_cluster_counts(self):
        fx, _ = data.load_fixture()
        snap = data.load_snapshot()
        p = data.list_payload(snap, 86, None, "x", fx)
        self.assertEqual(p["gaps_general"], data.GAPS)
        self.assertTrue(all(isinstance(c["gaps"], dict) for c in p["clusters"]))
        self.assertTrue(any("32 of 250 AEP" in g for g in p["gaps_general"]))
        none = data.list_payload(snap, 86, None, "x", None)
        self.assertTrue(all(c["gaps"] is None for c in none["clusters"]))

    def test_detail_building_gap_flags(self):
        fx, _ = data.load_fixture()
        d = data.cluster_detail(data.load_snapshot(), 86, "12250-1", fx, None)
        self.assertTrue(any(f["key"] == "erp_only" for b in d["buildings"] for f in b["gap_flags"]))


class Data(unittest.TestCase):
    def test_clusters_sorted_by_rank(self):
        self.assertEqual([c["pid"] for c in data.district_clusters(SNAP, 86)], ["a-1", "b-1"])
        self.assertEqual(data.district_clusters(SNAP, 99), [])

    def test_rate_is_exact_and_excludes_small_buildings(self):
        self.assertEqual(data.district_rate(LOTS), Fraction(15, 30))
        self.assertIsNone(data.district_rate([{"units": 3, "openc": 1}]))

    def test_row_rounds_for_display_only(self):
        r = data.cluster_row(data.district_clusters(SNAP, 86)[0])
        self.assertEqual((r["score"], r["buildings"], r["units"], r["open_c"]), (2.36, 3, 162, 611))

    def test_rate_missing_fixture_is_reported(self):
        rate, note = data.load_district_rate("/nonexistent/fx.json")
        self.assertIsNone(rate)
        self.assertIn("not available", note)

    def test_format1_snapshot_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t, "s.json"); p.write_text(json.dumps({"districts": {}}))
            with self.assertRaises(ValueError):
                data.load_snapshot(p)

    def test_real_snapshot_has_22_clusters_in_ad86(self):
        self.assertEqual(len(data.district_clusters(data.load_snapshot(), 86)), 22)


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        sp = Path(cls.tmp.name, "s.json"); sp.write_text(json.dumps(SNAP))
        fp = Path(cls.tmp.name, "f.json"); fp.write_text(json.dumps({"lots": LOTS}))
        cls.srv = server.make_server(server.App(sp, 86, fp), 0)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def get(self, path, host=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        if host:
            req.add_header("Host", host)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_binds_loopback_only(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

    def test_cluster_list(self):
        code, body = self.get("/api/clusters")
        d = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual([c["rank"] for c in d["clusters"]], [1, 2])
        self.assertEqual(d["rate"]["num"] / d["rate"]["den"], 0.5)

    def test_non_local_host_rejected(self):
        self.assertEqual(self.get("/api/clusters", host="evil.example")[0], 403)
        self.assertEqual(self.get("/api/clusters", host="localhost:8086")[0], 200)

    def test_static_and_traversal(self):
        self.assertEqual(self.get("/")[0], 200)
        self.assertEqual(self.get("/..%2f__init__.py")[0], 404)

    def test_post_not_served(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/clusters", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req)
        self.assertEqual(cm.exception.code, 404)

    def test_host_ok(self):
        for h, ok in [("127.0.0.1:8086", True), ("localhost", True), ("[::1]:80", True), ("a.com", False), (None, False)]:
            self.assertEqual(server.host_ok(h), ok, h)


if __name__ == "__main__":
    unittest.main()


class Detail(unittest.TestCase):
    """cluster_detail against the committed snapshot and fixture (both offline)."""

    @classmethod
    def setUpClass(cls):
        cls.snap = data.load_snapshot()
        cls.fx, err = data.load_fixture()
        assert cls.fx, err
        cls.rate = cls.fx.rate()

    def detail(self, pid):
        return data.cluster_detail(self.snap, 86, pid, self.fx, self.rate)

    def test_weakest_building_arithmetic_is_exact(self):
        d = self.detail("2963-1")
        sc = d["score_check"]
        self.assertEqual((sc["open_c"], sc["units"], sc["rate"]["num"], sc["rate"]["den"]), (130, 55, 26, 11))
        self.assertTrue(sc["matches"])
        self.assertTrue(sc["above_district_rate"])
        self.assertEqual(d["district_rate"]["num"], 20293)

    def test_every_snapshot_score_matches_its_weakest_core_building(self):
        for c in data.district_clusters(self.snap, 86):
            self.assertTrue(self.detail(c["pid"])["score_check"]["matches"], c["pid"])

    def test_core_buildings_within_400m_of_anchor(self):
        for c in data.district_clusters(self.snap, 86):
            for b in self.detail(c["pid"])["buildings"]:
                if b["role"] in ("anchor", "core"):
                    self.assertTrue(b["within_radius"], (c["pid"], b["bbl"], b["dist_m"]))
                    self.assertTrue(b["in_district"], (c["pid"], b["bbl"]))

    def test_roles_and_pooled_comparison(self):
        d = self.detail("2061-1")
        self.assertEqual([b["role"] for b in d["buildings"]], ["anchor", "core", "core", "extra"])
        self.assertEqual((d["cluster"]["open_c"], d["cluster"]["units"]), (143, 139))
        self.assertTrue(d["rank_order_ok"])

    def test_unknown_cluster(self):
        self.assertIsNone(self.detail("nope"))

    def test_fixture_unavailable_degrades(self):
        fx, err = data.load_fixture("/nonexistent/fx.json")
        self.assertIsNone(fx)
        d = data.cluster_detail(self.snap, 86, "2963-1", None, None, err)
        self.assertIn("not available", d["unavailable"])
        self.assertEqual(len(d["buildings"]), 3)
        self.assertTrue(all(b["links"] for b in d["buildings"]))

    def test_erp_only_flag_uses_map_logic(self):
        m = data.wl_map()
        base = {"rs": False, "afford": False, "sevena": False, "aep": None, "erp": None, "fin": None}
        self.assertTrue(m.erp_only(dict(base, erp="2025-09-04")))
        self.assertFalse(m.erp_only(dict(base, erp="2025-09-04", aep="x")))
        self.assertFalse(m.erp_only(dict(base, rs=True, erp="2025-09-04")))
        self.assertFalse(m.erp_only(base))
        self.assertFalse(m.has_program(base))

    def test_in_geometry_respects_holes(self):
        sq = [[0, 0], [10, 0], [10, 10], [0, 10]]
        hole = [[4, 4], [6, 4], [6, 6], [4, 6]]
        g = {"type": "Polygon", "coordinates": [sq, hole]}
        self.assertTrue(data.in_geometry(1, 1, g))
        self.assertFalse(data.in_geometry(5, 5, g))
        self.assertFalse(data.in_geometry(11, 1, g))

    def test_links_use_block_and_lot(self):
        names = {l["name"]: l["url"] for l in data.links("2031970023", "2290 Davidson Avenue")}
        self.assertIn("block=3197&lot=23", names["Open Data wvxf-dwi5 (rows)"])
        self.assertTrue(names["ZoLa"].endswith("/2/3197/23"))


class BuildingIds(unittest.TestCase):
    class Resp:
        def __init__(self, body): self.body = body
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self): return self.body

    def test_ids_parsed_per_bbl(self):
        rows = json.dumps([{"boroid": "2", "block": "3145", "lot": "31", "buildingid": "114429"},
                           {"boroid": "2", "block": "3145", "lot": "31", "buildingid": "5"}]).encode()
        seen = []
        got, err = data.hpd_building_ids(["2031450031"], opener=lambda url, timeout: seen.append(url) or self.Resp(rows))
        self.assertIsNone(err)
        self.assertEqual(got, {"2031450031": ["114429", "5"]})
        self.assertIn("3145", seen[0])

    def test_fails_soft(self):
        def boom(url, timeout): raise OSError("offline")
        got, err = data.hpd_building_ids(["2031450031"], opener=boom)
        self.assertEqual(got, {})
        self.assertIn("not available", err)

    def test_links_use_building_page_when_known(self):
        ls = data.links("2031450031", "2263 Tiebout Avenue", ["114429"])
        self.assertEqual(ls[0]["url"], "https://hpdonline.nyc.gov/hpdonline/building/114429/overview")
        self.assertEqual(data.links("2031450031", "x")[0]["url"], "https://hpdonline.nyc.gov/")


class DetailServer(unittest.TestCase):
    def test_cluster_endpoint(self):
        app = server.App(data.DEFAULT_SNAPSHOT, 86, open_data=False)
        srv = server.make_server(app, 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            with urllib.request.urlopen(base + "/api/cluster?pid=17790-1%20(a)") as r:
                d = json.loads(r.read())
            self.assertEqual(d["rank"], 1)
            self.assertEqual(len(d["buildings"]), 9)
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(base + "/api/cluster?pid=zzz")
            self.assertEqual(cm.exception.code, 404)
        finally:
            srv.shutdown(); srv.server_close()
