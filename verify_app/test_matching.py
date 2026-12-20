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


if __name__ == "__main__":
    unittest.main()
