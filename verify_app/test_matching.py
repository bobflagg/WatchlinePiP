import unittest

from verify_app import matching


def cl(pid, rank, *bbls):
    return {"pid": pid, "rank": rank, "bbls": list(bbls)}


def rec(pid, *bbls, district=86, rank=5):
    return {"district": district, "pid": pid, "bbls": list(bbls), "rank": rank, "reviewer": "x"}


class Match(unittest.TestCase):
    def test_same_buildings_new_id_is_unchanged(self):
        m, u = matching.match_records([rec("100-1", "a", "b", "c")], [cl("900-1", 3, "a", "b", "c")], 86)
        self.assertEqual(list(m), ["900-1"])
        self.assertFalse(m["900-1"]["changed"])
        self.assertEqual((m["900-1"]["rank_then"], m["900-1"]["rank_now"], u), (5, 3, []))

    def test_same_id_different_buildings_is_not_matched_by_id(self):
        m, u = matching.match_records([rec("100-1", "a", "b", "c")], [cl("100-1", 1, "x", "y", "z")], 86)
        self.assertEqual(m, {})
        self.assertEqual(len(u), 1)

    def test_added_building_is_changed(self):
        m, _ = matching.match_records([rec("2061-1", "a", "b", "c", "d")], [cl("2061-1", 11, "a", "b", "c", "d", "e")], 86)
        r = m["2061-1"]
        self.assertTrue(r["changed"])
        self.assertEqual((r["added"], r["dropped"]), (["e"], []))

    def test_dropped_building_is_changed(self):
        m, _ = matching.match_records([rec("p", "a", "b", "c")], [cl("p", 2, "a", "b")], 86)
        self.assertEqual((m["p"]["added"], m["p"]["dropped"], m["p"]["changed"]), ([], ["c"], True))

    def test_cluster_gone_is_unmatched(self):
        m, u = matching.match_records([rec("p", "a", "b", "c")], [cl("q", 1, "x", "y", "z")], 86)
        self.assertEqual((m, [e["pid"] for e in u]), ({}, ["p"]))

    def test_other_districts_are_ignored(self):
        m, u = matching.match_records([rec("p", "a", "b", district=28)], [cl("p", 1, "a", "b")], 86)
        self.assertEqual((m, u), ({}, []))

    def test_one_record_per_cluster_and_best_overlap_wins(self):
        recs = [rec("old1", "a", "b", "c"), rec("old2", "a", "b", "c", "d")]
        m, u = matching.match_records(recs, [cl("n", 1, "a", "b", "c", "d")], 86)
        self.assertEqual(m["n"]["entry"]["pid"], "old2")
        self.assertEqual([e["pid"] for e in u], ["old1"])

    def test_split_cluster_pairs_with_the_larger_part(self):
        m, _ = matching.match_records([rec("p", "a", "b", "c", "d")], [cl("n1", 1, "a", "b", "c"), cl("n2", 2, "d", "e", "f")], 86)
        self.assertEqual(list(m), ["n1"])
        self.assertEqual(m["n1"]["dropped"], ["d"])

    def test_agrees_with_diff_snapshots_pairing(self):
        ds = matching.diff_snapshots()
        old = {"o": {"bbls": ["a", "b", "c"]}}
        new = {"n": {"bbls": ["a", "b", "c", "d"]}}
        m, _ = matching.match_records([rec("o", "a", "b", "c")], [cl("n", 1, "a", "b", "c", "d")], 86)
        self.assertEqual(list(m), list(ds.match(old, new).values()))


class Status(unittest.TestCase):
    CLUSTERS = [cl("a", 1, "1", "2", "3"), cl("b", 2, "4", "5", "6"), cl("c", 3, "7", "8", "9"), cl("d", 21, "10", "11", "12")]

    def payload(self):
        return {"clusters": [{"pid": c["pid"], "rank": c["rank"]} for c in self.CLUSTERS]}

    def test_three_statuses(self):
        recs = [rec("x", "1", "2", "3"), rec("y", "4", "5", "6", "99")]
        st, un = matching.statuses(recs, self.CLUSTERS, 86)
        self.assertEqual([st[p]["status"] for p in "abcd"], ["verified", "needs re-check", "unreviewed", "unreviewed"])
        self.assertEqual((st["b"]["added"], st["b"]["dropped"]), ([], ["99"]))
        self.assertEqual((st["a"]["reviewer"], un), ("x", []))

    def test_annotate_counts_top_20_and_all_and_orphans(self):
        recs = [rec("x", "1", "2", "3"), rec("y", "4", "5", "6", "99"), rec("gone", "70", "71", "72")]
        p = matching.annotate(self.payload(), recs, self.CLUSTERS, 86)
        self.assertEqual([r["status"] for r in p["clusters"]], ["verified", "needs re-check", "unreviewed", "unreviewed"])
        self.assertEqual(p["summary"]["top"], {"n": 20, "verified": 1, "needs re-check": 1, "unreviewed": 1, "total": 3})
        self.assertEqual(p["summary"]["all"]["total"], 4)
        self.assertEqual([o["pid"] for o in p["orphan_records"]], ["gone"])

    def test_verified_in_another_district_leaves_cluster_unreviewed(self):
        st, _ = matching.statuses([rec("x", "1", "2", "3", district=28)], self.CLUSTERS, 86)
        self.assertEqual(st["a"]["status"], "unreviewed")


class Api(unittest.TestCase):
    def test_list_endpoint_reports_status_from_the_records_file(self):
        import json, tempfile, threading, urllib.request
        from pathlib import Path
        from verify_app import data, server
        snap = data.load_snapshot()
        first = data.district_clusters(snap, 86)[0]
        with tempfile.TemporaryDirectory() as d:
            vp = Path(d) / "v.json"
            vp.write_text(json.dumps([{"district": 86, "pid": "old", "bbls": first["bbls"][:-1], "reviewer": "T", "date": "2026-01-01"}]))
            srv = server.make_server(server.App(data.DEFAULT_SNAPSHOT, 86, open_data=False, verified_path=vp), 0)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                j = json.load(urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/clusters"))
            finally:
                srv.shutdown()
        row = next(r for r in j["clusters"] if r["pid"] == first["pid"])
        self.assertEqual((row["status"], len(row["added"]), row["reviewer"]), ("needs re-check", 1, "T"))
        self.assertEqual(j["summary"]["all"]["needs re-check"], 1)


if __name__ == "__main__":
    unittest.main()
