import json, subprocess, sys, tempfile, threading, unittest, urllib.error, urllib.request
from pathlib import Path

from verify_app import data, records, server

SNAPSHOT = data.DEFAULT_SNAPSHOT
SEED = [{"district": 28, "pid": "2349-1", "bbls": ["4033560023"], "reviewer": "X", "date": "2026-01-01", "notes": "n",
         "snapshot": "2026-12-10", "label": "l", "rank": 4, "score": 0.1, "building_cut": 0.5}]
PID = "2963-1"


def payload(**kw):
    p = {"pid": PID, "reviewer": "Test Reviewer", "notes": "looked at HPD", "not_checked": "ACRIS, DOS filings",
         "other": "", "results": {}}
    p.update(kw)
    return p


class Records(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name, "v.json")
        self.path.write_text(json.dumps(SEED, indent=1) + "\n")
        self.snap = data.load_snapshot()
        self.cluster = data.district_clusters(self.snap, 86)[1]
        self.assertEqual(self.cluster["pid"], PID)

    def tearDown(self):
        self.tmp.cleanup()

    def save(self, **kw):
        return records.save(self.path, SNAPSHOT, self.snap, 86, PID, payload(**kw), {})

    def test_entry_is_byte_identical_to_the_cli(self):
        e = self.save(results={"ownership|2031970023": "ok", "violations|2031970023": "differs", "own-overall": "could not confirm"})
        other = Path(self.tmp.name, "cli.json")
        other.write_text(json.dumps(SEED, indent=1) + "\n")
        subprocess.run([sys.executable, str(data.ROOT / "scripts" / "verify_cluster.py"), str(SNAPSHOT), "--district", "86",
                        "--pid", PID, "--reviewer", e["reviewer"], "--notes", e["notes"], "--file", str(other)],
                       check=True, capture_output=True)
        self.assertEqual(self.path.read_bytes(), other.read_bytes())

    def test_other_entries_untouched_and_remove_restores_file(self):
        before = self.path.read_bytes()
        self.save()
        self.assertEqual(len(records.read_entries(self.path)), 2)
        records.remove(self.path, SNAPSHOT, self.snap, 86, PID)
        self.assertEqual(self.path.read_bytes(), before)

    def test_resaving_replaces_not_duplicates(self):
        self.save(); self.save(notes="second pass")
        es = [e for e in records.read_entries(self.path) if e["district"] == 86]
        self.assertEqual(len(es), 1)
        self.assertIn("second pass", es[0]["notes"])

    def test_notes_state_what_was_not_checked(self):
        e = self.save(results={"building|2031970023": "ok"}, other="possible HDFC")
        n = e["notes"]
        self.assertIn("NOT CHECKED: ACRIS, DOS filings", n)
        self.assertIn("Ownership call: not answered.", n)
        self.assertIn("building 1/0/2", n)
        self.assertIn("Other flags: possible HDFC", n)

    def test_reviewer_and_not_checked_required(self):
        for kw in ({"reviewer": " "}, {"not_checked": ""}):
            with self.assertRaises(records.SaveError):
                self.save(**kw)
        self.assertEqual(records.read_entries(self.path), SEED)

    def test_rejects_unknown_items_and_results(self):
        for res in ({"building|999": "ok"}, {"bogus|2031970023": "ok"}, {"building|2031970023": "fine"}, {"own-overall": "maybe"}):
            with self.assertRaises(records.SaveError):
                self.save(results=res)
        self.assertEqual(records.read_entries(self.path), SEED)

    def test_remove_without_entry_and_unknown_cluster(self):
        with self.assertRaises(records.SaveError):
            records.remove(self.path, SNAPSHOT, self.snap, 86, PID)
        with self.assertRaises(records.SaveError):
            records.remove(self.path, SNAPSHOT, self.snap, 86, "nope")

    def test_match_is_by_buildings_not_id(self):
        self.save()
        renumbered = records.find_entry(records.read_entries(self.path), 86, self.cluster["bbls"][:1])
        self.assertEqual(renumbered["pid"], PID)
        self.assertIsNone(records.find_entry(records.read_entries(self.path), 79, self.cluster["bbls"]))


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name, "v.json")
        cls.path.write_text("[]\n")
        cls.srv = server.make_server(server.App(SNAPSHOT, 86, open_data=False, verified_path=cls.path), 0)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def post(self, path, body, headers=None, raw=None):
        h = {"Content-Type": "application/json"}
        h.update(headers or {})
        req = urllib.request.Request(self.base + path, data=raw if raw is not None else json.dumps(body).encode(), method="POST", headers=h)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_save_show_remove_round_trip(self):
        code, j = self.post("/api/save", payload())
        self.assertEqual(code, 200)
        self.assertEqual(j["saved"]["pid"], PID)
        with urllib.request.urlopen(self.base + "/api/cluster?pid=" + PID) as r:
            self.assertEqual(json.loads(r.read())["verified"]["reviewer"], "Test Reviewer")
        self.assertEqual(self.post("/api/remove", {"pid": PID})[0], 200)
        self.assertEqual(json.loads(self.path.read_text()), [])
        with urllib.request.urlopen(self.base + "/api/cluster?pid=" + PID) as r:
            self.assertIsNone(json.loads(r.read())["verified"])

    def test_validation_error_is_400_with_message(self):
        code, j = self.post("/api/save", payload(not_checked=""))
        self.assertEqual(code, 400)
        self.assertIn("did not check", j["error"])
        self.assertEqual(json.loads(self.path.read_text()), [])

    def test_guards(self):
        self.assertEqual(self.post("/api/save", payload(), headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.post("/api/save", payload(), headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.post("/api/save", payload(), headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.post("/api/save", None, raw=b"{not json")[0], 400)
        self.assertEqual(self.post("/api/save", None, raw=b"[1]")[0], 400)
        self.assertEqual(self.post("/api/other", {})[0], 404)
        req = urllib.request.Request(self.base + "/api/save")           # GET must not save
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req)
        self.assertEqual(cm.exception.code, 404)
        self.assertEqual(json.loads(self.path.read_text()), [])


if __name__ == "__main__":
    unittest.main()
