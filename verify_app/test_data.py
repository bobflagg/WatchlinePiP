import json, tempfile, threading, unittest, urllib.error, urllib.request
from fractions import Fraction
from pathlib import Path

from verify_app import data, server

SNAP = {"format": 2, "generated": "2026-12-10", "data_through": "2026-11-26", "label": "x",
        "districts": {"86": {
            "b-1": {"rank": 2, "score": 1.5, "score_mean": 1.6, "bbls": ["1", "2", "3"], "units": 30, "open_c": 40, "nodes": [1]},
            "a-1": {"rank": 1, "score": 2.3636, "score_mean": 3.7716, "bbls": ["4", "5", "6"], "units": 162, "open_c": 611, "nodes": [2]}}}}
LOTS = [{"units": 10, "openc": 5}, {"units": 5, "openc": 99}, {"units": 20, "openc": 10}]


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
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/clusters", data=b"{}", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req)
        self.assertEqual(cm.exception.code, 404)

    def test_host_ok(self):
        for h, ok in [("127.0.0.1:8086", True), ("localhost", True), ("[::1]:80", True), ("a.com", False), (None, False)]:
            self.assertEqual(server.host_ok(h), ok, h)


if __name__ == "__main__":
    unittest.main()
